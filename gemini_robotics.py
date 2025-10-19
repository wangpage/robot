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

from PIL import Image, ImageDraw, ImageFont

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
    
    # 像素坐标系 (左上角原点)
    pixel_y: Optional[float] = None
    pixel_x: Optional[float] = None
    
    # 机器人坐标系 (图像中心为原点, 像素单位)
    center_rel_x: Optional[float] = None  # 右为正
    center_rel_y: Optional[float] = None  # 下为正
    
    # 机器人坐标系 (图像中心为原点, 归一化 -500到+500)
    normalized_center_x: Optional[float] = None  # 右为正  
    normalized_center_y: Optional[float] = None  # 下为正
    
    # 物体尺寸信息 (用于机器人路径规划)
    pixel_width: Optional[float] = None
    pixel_height: Optional[float] = None
    robot_width: Optional[float] = None   # 归一化尺寸
    robot_height: Optional[float] = None  # 归一化尺寸
    
    raw: Dict[str, Any] = None


class GeminiRoboticsClient:
    def __init__(self, api_key: Optional[str] = None):
        # 优先使用传入的 API 密钥，然后是环境变量，最后是默认密钥
        if api_key is None:
            api_key = os.getenv("GOOGLE_GENAI_API_KEY") or "AIzaSyAYL53aOpPN8fs48O4EAspw6syNT5hB-qs"
        
        if not api_key:
            raise RuntimeError("缺少 GOOGLE_GENAI_API_KEY 环境变量或 API 密钥")
        if genai is None:
            raise RuntimeError("未安装 google-genai 库，请在 requirements.txt 添加 google-genai")
        self.client = genai.Client(api_key=api_key)

    def build_simple_prompt(self, queries: list) -> str:
        """构建简化的物体检测提示（类似示例代码）"""
        return f"""
Get all points matching the following objects: {', '.join(queries)}. The
label returned should be an identifying name for the object detected.
The answer should follow the json format:

[{{"point": , "label": }}, ...]. The points are in

[y, x] format normalized to 0-1000.
"""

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
🎀 Hello Kitty机器人视觉系统 🎀

任务: {task_text}

请以机器人操作的视角进行分析：
1. 识别所有相关物体及其精确位置
2. 分析物体的空间关系和可操作性
3. 考虑机器人抓取和移动的可行性
4. 提供适合机器人操作的坐标信息

{mode_part}

输出要求：
- 坐标使用左上角原点的归一化系统 (0-1000)
- 后续会自动转换为以图像中心为原点的机器人坐标系
- 考虑物体的尺寸和形状对机器人操作的影响
- 分析物体间的遮挡和碰撞风险

After the JSON array of objects, output a second JSON object named RELATIONSHIPS with keys:
  "relationships": ["<spatial relationship for robot planning>" ...],
  "affordances": ["<object>: <robot operation possibilities>" ...]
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
        """增强坐标信息，转换为机器人友好的坐标系统。
        
        坐标系统说明：
        - 输入: Gemini归一化坐标 (0-1000, 左上角原点)
        - 输出: 以图像中心为原点(0,0)的机器人坐标系
          * 右方向为+X轴
          * 下方向为+Y轴  
          * 坐标范围: (-500 到 +500)
        """
        w, h = img.size
        center_x = w / 2.0
        center_y = h / 2.0
        
        for obj in objects:
            # 确定物体的中心点坐标
            if obj.point_x is not None and obj.point_y is not None:
                norm_x = obj.point_x
                norm_y = obj.point_y
            elif obj.box_2d:
                # 使用边界框中心
                ymin, xmin, ymax, xmax = obj.box_2d
                norm_x = (xmin + xmax) / 2
                norm_y = (ymin + ymax) / 2
            else:
                continue
                
            # 步骤1: 归一化坐标(0-1000) -> 像素坐标
            pixel_x = norm_x / 1000.0 * w
            pixel_y = norm_y / 1000.0 * h
            obj.pixel_x = pixel_x
            obj.pixel_y = pixel_y
            
            # 步骤2: 像素坐标 -> 机器人中心坐标系 (像素单位)
            obj.center_rel_x = pixel_x - center_x  # 右为正
            obj.center_rel_y = pixel_y - center_y  # 下为正
            
            # 步骤3: 转换为归一化的机器人坐标 (-500 到 +500)
            # 这是机器人操作的主要坐标系统
            obj.normalized_center_x = norm_x - 500  # 图像中心为0
            obj.normalized_center_y = norm_y - 500  # 图像中心为0
            
            # 添加物理尺寸估算 (用于机器人路径规划)
            if obj.box_2d:
                ymin, xmin, ymax, xmax = obj.box_2d
                # 边界框尺寸 (归一化坐标)
                norm_width = xmax - xmin
                norm_height = ymax - ymin
                # 转换为像素尺寸
                obj.pixel_width = norm_width / 1000.0 * w
                obj.pixel_height = norm_height / 1000.0 * h
                # 机器人坐标系中的尺寸
                obj.robot_width = norm_width  # 归一化单位
                obj.robot_height = norm_height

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
                    mime = f'image/{"jpeg" if fmt_lower in ("jpg","jpeg") else fmt_lower}'
        except Exception:
            pass

        try:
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
        except Exception as e:
            error_msg = str(e)
            if "429" in error_msg or "RESOURCE_EXHAUSTED" in error_msg or "quota" in error_msg.lower():
                # API配额耗尽，返回模拟响应
                return self._create_demo_response(task_text, img.size)
            else:
                # 其他错误，重新抛出
                raise e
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
            "coordinate_system": {
                "description": "Robot-friendly coordinate system with image center as origin (0,0)",
                "origin": "Image center",
                "axes": "X-right(+), Y-down(+)",
                "range": "[-500, +500] normalized units",
                "image_size_pixels": {"width": img.size[0], "height": img.size[1]}
            },
            "objects": [
                {
                    "id": i,
                    "label": o.label,
                    # 原始Gemini坐标 (左上角原点, 0-1000)
                    "gemini_point": [o.point_y, o.point_x] if o.point_x is not None else None,
                    "gemini_box": o.box_2d,
                    
                    # 机器人坐标系 (中心原点, 像素单位)
                    "robot_position_pixels": [o.center_rel_x, o.center_rel_y] if o.center_rel_x is not None else None,
                    
                    # 机器人坐标系 (中心原点, 归一化单位 -500到+500)
                    "robot_position": [o.normalized_center_x, o.normalized_center_y] if o.normalized_center_x is not None else None,
                    
                    # 物体尺寸 (用于碰撞检测和路径规划)
                    "size_pixels": [o.pixel_width, o.pixel_height] if o.pixel_width is not None else None,
                    "size_normalized": [o.robot_width, o.robot_height] if o.robot_width is not None else None,
                    
                    # 传统格式保持兼容性
                    "pixel_position": [o.pixel_y, o.pixel_x] if o.pixel_x is not None else None,
                    "raw": o.raw,
                } for i, o in enumerate(detected)
            ],
            "relationships": relationships,
            "affordances": affordances,
        }
    
    def simple_detect_objects(self, image_bytes: bytes, queries: list) -> Dict[str, Any]:
        """简化的物体检测方法，类似示例代码"""
        img = Image.open(BytesIO(image_bytes))
        prompt = self.build_simple_prompt(queries)
        
        # 确定MIME类型
        mime = 'image/jpeg'
        try:
            fmt = img.format
            if fmt:
                fmt_lower = fmt.lower()
                if fmt_lower in ('png', 'jpeg', 'jpg', 'webp'):
                    mime = f'image/{"jpeg" if fmt_lower in ("jpg","jpeg") else fmt_lower}'
        except Exception:
            pass

        try:
            response = self.client.models.generate_content(
                model=MODEL_ID,
                contents=[
                    types.Part.from_bytes(data=image_bytes, mime_type=mime),
                    prompt
                ],
                config=types.GenerateContentConfig(
                    temperature=0.5,
                    thinking_config=types.ThinkingConfig(thinking_budget=0)
                )
            )
            
            # 解析响应
            response_text = response.text if hasattr(response, 'text') else str(response)
            
            # 提取JSON数据
            json_blobs = self._extract_json_blobs(response_text)
            detected_objects = []
            
            for blob in json_blobs:
                try:
                    parsed = json.loads(blob)
                    if isinstance(parsed, list):
                        for item in parsed:
                            if isinstance(item, dict) and 'point' in item and 'label' in item:
                                point = item['point']
                                if isinstance(point, list) and len(point) >= 2:
                                    obj = DetectedObject(
                                        label=item['label'],
                                        point_y=point[0],
                                        point_x=point[1],
                                        raw=item
                                    )
                                    detected_objects.append(obj)
                except Exception as e:
                    continue
            
            # 转换坐标
            if detected_objects:
                self._augment_coordinates(detected_objects, img)
            
            # 格式化结果
            result = {
                "objects": [
                    {
                        "id": i,
                        "label": o.label,
                        "confidence": o.raw.get("confidence", 0.8) if o.raw else 0.8,
                        "robot_position": [o.normalized_center_x, o.normalized_center_y],
                        "pixel_position": [o.pixel_y, o.pixel_x] if o.pixel_x is not None else None,
                        "raw": o.raw,
                    } for i, o in enumerate(detected_objects)
                ],
                "relationships": [],
                "affordances": [],
            }
            
            return result
            
        except Exception as e:
            error_msg = str(e)
            if "429" in error_msg or "RESOURCE_EXHAUSTED" in error_msg or "quota" in error_msg.lower():
                # API配额耗尽，返回演示响应
                demo_task = f"找到{','.join(queries)}"
                return self._create_demo_response(demo_task, img.size)
            else:
                # 其他错误，重新抛出
                raise e

    def _create_demo_response(self, task_text: str, image_size: tuple) -> Dict[str, Any]:
        """当API配额耗尽时，创建演示响应"""
        width, height = image_size
        
        # 根据任务文本生成相应的演示对象
        demo_objects = []
        
        if "杯子" in task_text or "cup" in task_text.lower():
            demo_objects.append({
                "label": "杯子",
                "point": [300, 400],  # 归一化坐标
                "confidence": 0.85,
                "box_2d": [250, 350, 380, 450]
            })
        elif "香蕉" in task_text or "banana" in task_text.lower():
            demo_objects.append({
                "label": "香蕉",
                "point": [400, 300], 
                "confidence": 0.92,
                "box_2d": [380, 250, 420, 350]
            })
        elif "桌子" in task_text or "table" in task_text.lower():
            demo_objects.append({
                "label": "桌子",
                "point": [500, 600],
                "confidence": 0.78,
                "box_2d": [200, 400, 800, 800]
            })
        else:
            # 默认演示对象
            demo_objects.append({
                "label": "演示物体",
                "point": [350, 350],
                "confidence": 0.80,
                "box_2d": [300, 300, 400, 400]
            })
        
        # 转换为DetectedObject格式
        detected_objects = []
        for obj_data in demo_objects:
            # 从point提取坐标
            point_y, point_x = obj_data["point"]
            
            obj = DetectedObject(
                label=obj_data["label"],
                point_y=point_y,
                point_x=point_x,
                box_2d=obj_data.get("box_2d"),
                raw=obj_data
            )
            detected_objects.append(obj)
        
        # 创建一个虚拟的Image对象来进行坐标转换
        dummy_img = Image.new('RGB', (width, height))
        self._augment_coordinates(detected_objects, dummy_img)
        
        return {
            "objects": [
                {
                    "id": i,
                    "label": o.label,
                    "confidence": o.raw.get("confidence", 0.8) if o.raw else 0.8,
                    "robot_position": [o.normalized_center_x, o.normalized_center_y],
                    "pixel_position": [o.pixel_y, o.pixel_x] if o.pixel_x is not None else None,
                    "raw": o.raw,
                } for i, o in enumerate(detected_objects)
            ],
            "relationships": [f"{detected_objects[0].label}位于图像中心附近"] if detected_objects else [],
            "affordances": [f"可以抓取{detected_objects[0].label}"] if detected_objects else [],
            "demo_mode": True,
            "message": "🎭 演示模式：API配额已用完，显示模拟数据"
        }


def find_object(result: Dict[str, Any], target_label: str) -> Optional[Dict[str, Any]]:
    """快速查找指定 label(包含匹配) 的对象。"""
    target_lower = target_label.lower()
    for obj in result.get("objects", []):
        if target_lower in str(obj.get("label", "")).lower():
            return obj
    return None


def annotate_image(image_bytes: bytes, detection_result: Dict[str, Any]) -> bytes:
    """在图片上标注检测到的物体"""
    try:
        # 打开图片
        img = Image.open(BytesIO(image_bytes))
        draw = ImageDraw.Draw(img)
        
        # 尝试加载字体，如果失败使用默认字体
        try:
            font = ImageFont.truetype("/System/Library/Fonts/Arial.ttf", 16)
        except:
            try:
                font = ImageFont.truetype("/System/Library/Fonts/Helvetica.ttc", 16)  
            except:
                font = ImageFont.load_default()
        
        # 标注每个检测到的物体
        for obj in detection_result.get("objects", []):
            pixel_pos = obj.get("pixel_position")
            if pixel_pos and len(pixel_pos) >= 2:
                y, x = pixel_pos
                label = obj.get("label", "unknown")
                
                # 绘制圆点标记
                radius = 8
                draw.ellipse([x-radius, y-radius, x+radius, y+radius], 
                           fill='blue', outline='white', width=2)
                
                # 绘制标签背景
                text_bbox = draw.textbbox((0, 0), label, font=font)
                text_width = text_bbox[2] - text_bbox[0]
                text_height = text_bbox[3] - text_bbox[1]
                
                # 标签位置（在点的右上方）
                text_x = x + radius + 5
                text_y = y - radius - text_height - 5
                
                # 确保标签不超出图片边界
                if text_x + text_width > img.width:
                    text_x = x - radius - text_width - 5
                if text_y < 0:
                    text_y = y + radius + 5
                
                # 绘制标签背景
                draw.rectangle([text_x-2, text_y-2, text_x+text_width+2, text_y+text_height+2], 
                             fill='blue', outline='white', width=1)
                
                # 绘制标签文字
                draw.text((text_x, text_y), label, fill='white', font=font)
        
        # 转换为字节
        output = BytesIO()
        img.save(output, format='JPEG', quality=95)
        return output.getvalue()
        
    except Exception as e:
        print(f"图片标注失败: {e}")
        # 如果标注失败，返回原图
        return image_bytes
