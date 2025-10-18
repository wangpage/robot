import os
import base64
from openai import OpenAI

# 创建客户端
client = OpenAI(
    api_key="sk-edceb2320b8c418bacd68f7fc254203f",  # 你的 DashScope API Key
    base_url="https://dashscope.aliyuncs.com/compatible-mode/v1",
)

# 指定本地图片路径（可为 jpg/png/gif/bmp/tiff/webp/heic/svg/pdf/ai/ico/psd）
image_path = "/Users/peizhewang/Desktop/seeed/dog_and_girl.jpeg"  # ← 修改为你自己的图片路径

# 打开图片并上传（将二进制转换为 base64 字符串，构造 data URL 以兼容 image_url）
with open(image_path, "rb") as image_file:
    image_bytes = image_file.read()
    image_b64 = base64.b64encode(image_bytes).decode("utf-8")

    # 根据文件扩展名推断 MIME 类型（默认 image/jpeg）
    _, ext = os.path.splitext(image_path)
    ext = ext.lower().lstrip('.')
    mime_map = {
        'jpg': 'jpeg',
        'jpeg': 'jpeg',
        'png': 'png',
        'gif': 'gif',
        'bmp': 'bmp',
        'tiff': 'tiff',
        'webp': 'webp',
        'heic': 'heic',
        'svg': 'svg+xml'
    }
    mime_sub = mime_map.get(ext, 'jpeg')
    data_url = f"data:image/{mime_sub};base64,{image_b64}"

    completion = client.chat.completions.create(
        model="qwen-vl-plus",
        messages=[
            {
                "role": "user",
                "content": [
                    {
                        "type": "image_url",  # 使用 image_url 并传入 data URL
                        "image_url": data_url,
                    },
                    {"type": "text", "text": "这是什么？"},
                ],
            }
        ],
    )

# 输出结果（安全读取 message 内容）
msg = completion.choices[0].message
content = None
if isinstance(msg, dict):
    content = msg.get("content")
else:
    # ChatCompletionMessage 可能是一个对象，尝试访问属性或转换为 dict
    content = getattr(msg, "content", None)

print(content)
