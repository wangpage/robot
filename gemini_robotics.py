"""Gemini Robotics-ER 1.5 集成封装。

功能:
1. 上传单张图片 + 任务文本 (如 "找到香蕉")，向 Gemini Robotics-ER 模型发送请求。
2. 要求模型返回对象点或边界框，并附带对象与场景关系、可供性 (affordances) 推理。
3. 将模型输出的 0-1000 归一化 top-left 原点坐标转换为以图片中心为原点的坐标。
4. 提供统一的数据结构：{"objects": [...], "relationships": [...]}。

坐标体系:
- 模型输出使用规范化整数 [y, x] (0-1000, 原点左上)。
- 我们转换成:
    * pixel_y, pixel_x : 像素坐标。
    * center_rel_x, center_rel_y : 以中心为原点的相对像素坐标 (右/下为正)。
    * normalized_center_x, normalized_center_y : 以中心为原点的归一化坐标 (-500..+500)。

依赖: google-genai, pillow

注意: 需要环境变量 GOOGLE_GENAI_API_KEY。
"""

from __future__ import annotations

import os
import json
import re
from dataclasses import dataclass
from typing import List, Optional, Any, Dict
from io import BytesIO

from PIL import Image

try:
    from google import genai
    from google.genai import types
except ImportError:  # 允许还未安装的情况
    genai = None
    types = None


MODEL_ID = "gemini-robotics-er-1.5-preview"


@dataclass
class DetectedObject:
    label: str
    point_y: Optional[int] = None
    point_x: Optional[int] = None
    box_2d: Optional[List[int]] = None  # [ymin, xmin, ymax, xmax]
    # 像素坐标
    pixel_y: Optional[float] = None
    pixel_x: Optional[float] = None
    # 以中心为原点的像素相对坐标
    center_rel_x: Optional[float] = None
    center_rel_y: Optional[float] = None
    # 以中心为原点的归一化坐标 (-500..500)
    normalized_center_x: Optional[float] = None
    normalized_center_y: Optional[float] = None
    raw: Dict[str, Any] = None


class GeminiRoboticsClient:
    def __init__(self, api_key: Optional[str] = None):
        api_key = api_key or os.environ.get("GOOGLE_GENAI_API_KEY")
        if not api_key:
            raise RuntimeError("缺少 GOOGLE_GENAI_API_KEY 环境变量")
        if genai is None:
            raise RuntimeError("未安装 google-genai 库，请在 requirements.txt 添加 google-genai")
        self.client = genai.Client(api_key=api_key)

    def build_prompt(self, task_text: str, detect_mode: str = "point") -> str:
        """构建提示。
        detect_mode: 'point' | 'box' | 'both'
        """
        mode_part = {
            "point": "Return up to 20 objects as JSON array of points: [{\"point\": [y, x], \"label\": <label>}]. The points must be integers normalized 0-1000.",
            "box": "Return up to 20 objects as JSON array of boxes: [{\"box_2d\": [ymin, xmin, ymax, xmax], \"label\": <label>}]. All values integers normalized 0-1000.",
            "both": "Return up to 20 objects with both point and box if possible: [{\"point\": [y, x], \"box_2d\": [ymin, xmin, ymax, xmax], \"label\": <label>}]. All integers normalized 0-1000.",
        }[detect_mode]

        prompt = f"""
You are a robotics embodied reasoning model. Task: {task_text}.
Identify relevant objects, infer their affordances (what actions they enable) and spatial relationships.
{mode_part}
After the JSON array of objects, output a second JSON object named RELATIONSHIPS with keys:
  "relationships": ["<natural-language relationship sentence>" ...],
  "affordances": ["<object>: <affordance description>" ...]
Only output valid JSON; do not include code fencing or explanations outside JSON.
If no objects found, return [] for objects and empty arrays for relationships and affordances.
""".strip()
        return prompt

    def _extract_json_blobs(self, text: str) -> List[str]:
        """提取文本中的 JSON 片段。"""
        # 简单正则匹配 JSON 数组或对象。可能返回多个，选第一个为对象列表，第二个为关系。
        json_candidates = []
        # 匹配数组或对象最外层
        pattern = re.compile(r'(\{[^{}]*?(?:\{[^{}]*?\}[^{}]*?)*\}|\[[^\[\]]*?(?:\[[^\[\]]*?\][^\[\]]*?)*\])', re.DOTALL)
        for m in pattern.finditer(text):
            blob = m.group(0).strip()
            if blob:
                json_candidates.append(blob)
        return json_candidates

    def _parse_objects(self, data: Any) -> List[DetectedObject]:
        objects = []
        if not isinstance(data, list):
            return objects
        for item in data:
            if not isinstance(item, dict):
                continue
            label = str(item.get("label", ""))
            point = item.get("point")
            box = item.get("box_2d")
            dobj = DetectedObject(label=label, raw=item)
            if isinstance(point, list) and len(point) == 2 and all(isinstance(v, (int, float)) for v in point):
                dobj.point_y, dobj.point_x = int(point[0]), int(point[1])
            if isinstance(box, list) and len(box) == 4 and all(isinstance(v, (int, float)) for v in box):
                dobj.box_2d = [int(v) for v in box]
            objects.append(dobj)
        return objects

    def _augment_coordinates(self, objects: List[DetectedObject], img: Image.Image):
        w, h = img.size
        for obj in objects:
            # 使用点中心，若没有 point 但有 box 则取 box 中心
            if obj.point_x is not None and obj.point_y is not None:
                norm_x = obj.point_x
                norm_y = obj.point_y
            elif obj.box_2d:
                ymin, xmin, ymax, xmax = obj.box_2d
                norm_x = (xmin + xmax) / 2
                norm_y = (ymin + ymax) / 2
            else:
                continue
            # 归一化(0-1000) -> 像素
            pixel_x = norm_x / 1000.0 * w
            pixel_y = norm_y / 1000.0 * h
            obj.pixel_x = pixel_x
            obj.pixel_y = pixel_y
            center_x = w / 2.0
            center_y = h / 2.0
            obj.center_rel_x = pixel_x - center_x
            obj.center_rel_y = pixel_y - center_y
            # 转换成归一化中心坐标 (-500..500)
            obj.normalized_center_x = norm_x - 500
            obj.normalized_center_y = norm_y - 500

    def analyze_image(self, image_bytes: bytes, task_text: str, detect_mode: str = "both", thinking_budget: int = 0) -> Dict[str, Any]:
        """主入口：分析图片返回对象与关系。"""
        img = Image.open(BytesIO(image_bytes))
        prompt = self.build_prompt(task_text, detect_mode=detect_mode)
        # 调用模型
        # 尝试按内容判定 mime
        mime = 'image/jpeg'
        try:
            fmt = img.format
            if fmt:
                fmt_lower = fmt.lower()
                if fmt_lower in ('png', 'jpeg', 'jpg', 'webp'):
                    mime = f'image/{'jpeg' if fmt_lower in ('jpg','jpeg') else fmt_lower}'
        except Exception:
            pass

        response = self.client.models.generate_content(
            model=MODEL_ID,
            contents=[
                types.Part.from_bytes(data=image_bytes, mime_type=mime),
                prompt
            ],
            config=types.GenerateContentConfig(
                temperature=0.3,
                thinking_config=types.ThinkingConfig(thinking_budget=thinking_budget),
            )
        )
        # 收集文本
        full_text_parts = []
        for cand in getattr(response, 'candidates', []):
            for part in getattr(cand, 'content', []).parts:
                if getattr(part, 'text', None):
                    full_text_parts.append(part.text)
        raw_text = "\n".join(full_text_parts) if full_text_parts else getattr(response, 'text', '')

        # 提取 JSON
        json_blobs = self._extract_json_blobs(raw_text)
        objects_data = []
        relationships = []
        affordances = []
        parsed_second = False
        for blob in json_blobs:
            try:
                parsed = json.loads(blob)
            except Exception:
                continue
            if isinstance(parsed, list) and not objects_data:
                # 第一个列表认为是 objects
                objects_data = parsed
            elif isinstance(parsed, dict) and not parsed_second:
                parsed_second = True
                rels = parsed.get('relationships')
                affs = parsed.get('affordances')
                if isinstance(rels, list):
                    relationships = [str(r) for r in rels]
                if isinstance(affs, list):
                    affordances = [str(a) for a in affs]

        detected = self._parse_objects(objects_data)
        self._augment_coordinates(detected, img)

        return {
            "task": task_text,
            "raw_text": raw_text,
            "objects": [
                {
                    "label": o.label,
                    "point": [o.point_y, o.point_x] if o.point_x is not None else None,
                    "box_2d": o.box_2d,
                    "pixel": [o.pixel_y, o.pixel_x] if o.pixel_x is not None else None,
                    "center_relative_pixel": [o.center_rel_y, o.center_rel_x] if o.center_rel_x is not None else None,
                    "normalized_center": [o.normalized_center_y, o.normalized_center_x] if o.normalized_center_x is not None else None,
                    "raw": o.raw,
                } for o in detected
            ],
            "relationships": relationships,
            "affordances": affordances,
            "image_size": {"width": img.size[0], "height": img.size[1]},
        }


def find_object(result: Dict[str, Any], target_label: str) -> Optional[Dict[str, Any]]:
    """快速查找指定 label(包含匹配) 的对象。"""
    target_lower = target_label.lower()
    for obj in result.get("objects", []):
        if target_lower in str(obj.get("label", "")).lower():
            return obj
    return None
