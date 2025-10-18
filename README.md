# VLM ROS2 Interface - Demo

简单的 Flask 演示页面，模仿 VLM ROS2 Interface 的三列布局。通过 POST /analyze 调用兼容的百炼/OpenAI 风格 API 示例。

设置:

1. 创建虚拟环境并安装依赖

   python -m venv .venv
   source .venv/bin/activate
   pip install -r requirements.txt

2. 设置环境变量（将 key 替换为你的 API Key）

   export BAILIAN_API_KEY="sk-xxx"
   export BAILIAN_BASE_URL="https://dashscope.aliyuncs.com/compatible-mode/v1"

3. 运行

   python app.py

页面将在 http://localhost:5000 可见。图片可使用 `static/dog_and_girl.jpeg` 的默认预览，也可以输入外部 URL。

## Gemini Robotics-ER 1.5 集成

新增端点 `/robotics/analyze` 使用 Google Gemini Robotics-ER 1.5 预览模型完成具身推理：对象识别、空间关系、可供性与坐标转换。

环境变量:

```
export GOOGLE_GENAI_API_KEY="<你的 Google AI Studio API Key>"
```

安装依赖:

```
pip install -r requirements.txt
```

请求方式:

1. multipart/form-data
    - file: 图片
    - task: 任务文本 (例: 找到香蕉)
    - mode: point | box | both (默认 both)

2. JSON
```json
{
   "image_url": "data:<mime>;base64,<...>",
   "task": "找到香蕉",
   "mode": "both"
}
```

返回示例结构 (节选):
```json
{
   "data": {
      "task": "找到香蕉",
      "objects": [
         {
            "label": "small banana",
            "point": [376,508],
            "box_2d": [350,480,400,530],
            "pixel": [345.2,712.8],
            "center_relative_pixel": [-12.3,110.4],
            "normalized_center": [-124,8]
         }
      ],
      "relationships": ["banana near blue bowl"],
      "affordances": ["banana: can be grasped and placed"],
      "image_size": {"width": 1280, "height": 720}
   },
   "target": {"label": "small banana", ...}
}
```

坐标字段说明:
- point: 模型原始归一化 [y,x] (0-1000)
- pixel: 转换为像素 [y,x]
- center_relative_pixel: 以图像中心为原点的相对像素 [y,x]
- normalized_center: 原始 0-1000 平移到中心 (-500..500)

错误处理:
- 缺失图片或 image_url -> 400
- 模型调用失败 -> 500
- 未解析到 JSON 对象列表 -> objects 为空

扩展建议:
- 视频跟踪端点：支持上传视频并返回每帧对象轨迹
- 轨迹规划：提示请求返回移动路径点序列
- 多步骤编排：根据函数库输出操作序列 JSON
