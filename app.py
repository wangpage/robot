import os
from pathlib import Path
from flask import Flask, render_template, request, jsonify, url_for
from openai import OpenAI
import base64
import mimetypes
import uuid
import requests
from PIL import Image

# Gemini Robotics 集成
try:
    from gemini_robotics import GeminiRoboticsClient, find_object, annotate_image
except Exception:
    GeminiRoboticsClient = None
    find_object = None
    annotate_image = None

app = Flask(__name__)

# Load config from environment; fallback to a temporary key if not provided
# WARNING: embedding keys in code is insecure. This fallback is only for a local temporary demo.
API_KEY = "sk-edceb2320b8c418bacd68f7fc254203f"
BASE_URL = os.environ.get("BAILIAN_BASE_URL", "https://dashscope.aliyuncs.com/compatible-mode/v1")

# upload folder
WORKDIR = Path(__file__).resolve().parent
UPLOAD_FOLDER = WORKDIR / 'static' / 'uploads'
UPLOAD_FOLDER.mkdir(parents=True, exist_ok=True)


def upload_to_public_hosts(data_bytes: bytes, filename: str):
    """
    Try several public upload endpoints in order and return (url, provider) on success or (None, None).
    Providers tried: transfer.sh (PUT), 0x0.st (POST form), file.io (POST form)
    """
    # 1) transfer.sh via PUT
    try:
        r = requests.put(f'https://transfer.sh/{filename}', data=data_bytes, timeout=30)
        if r.status_code in (200, 201) and r.text:
            return r.text.strip(), 'transfer.sh'
    except Exception:
        pass

    # 2) 0x0.st via POST form
    try:
        files = {'file': (filename, data_bytes)}
        r = requests.post('https://0x0.st', files=files, timeout=30)
        if r.status_code in (200, 201) and r.text:
            # 0x0.st returns plain text URL
            return r.text.strip(), '0x0.st'
    except Exception:
        pass

    # 3) file.io via POST form (may return JSON with 'link')
    try:
        files = {'file': (filename, data_bytes)}
        r = requests.post('https://file.io', files=files, timeout=30)
        if r.status_code in (200, 201) and r.content:
            try:
                j = r.json()
                if j.get('success') and j.get('link'):
                    return j.get('link'), 'file.io'
            except Exception:
                pass
    except Exception:
        pass

    return None, None


def create_client():
    if not API_KEY:
        raise RuntimeError("请先在环境变量中设置 BAILIAN_API_KEY")
    return OpenAI(api_key=API_KEY, base_url=BASE_URL)


@app.route("/", methods=["GET"])
def index():
    return render_template("index.html")


@app.route("/analyze", methods=["POST"])
def analyze():
    # Support two modes:
    #  - multipart/form-data with file field 'file' and optional 'prompt' -> send image as base64
    #  - application/json with image_url and prompt -> send image by URL
    allowed_exts = {'.jpg', '.jpeg', '.png', '.gif', '.bmp', '.tiff', '.webp', '.heic', '.svg', '.pdf', '.ai', '.ico', '.psd'}

    prompt = None
    messages = None

    # If a file is uploaded directly, prefer that
    if 'file' in request.files:
        file = request.files['file']
        prompt = request.form.get('prompt', 'Describe what you see in this image')
        if file.filename == '':
            return jsonify({'error': 'no selected file'}), 400

        ext = Path(file.filename).suffix.lower()
        if ext not in allowed_exts:
            return jsonify({'error': f'invalid file extension: {ext}'}), 400

        # read bytes and save local copy
        data_bytes = file.read()
        if not data_bytes:
            return jsonify({'error': 'empty file'}), 400
        # save local copy with UUID name
        ext = Path(file.filename).suffix or '.jpg'
        filename = f"{uuid.uuid4().hex}{ext}"
        save_path = UPLOAD_FOLDER / filename
        with open(save_path, 'wb') as out_f:
            out_f.write(data_bytes)

        # Build a data URL (data:<mime>;base64,<b64>) and send it directly as image_url/video_url
        mime = file.mimetype or mimetypes.guess_type(file.filename)[0] or 'application/octet-stream'
        b64 = base64.b64encode(data_bytes).decode('ascii')
        data_url = f"data:{mime};base64,{b64}"

        # choose message type based on mime
        if mime.startswith('video/'):
            content_item = {'type': 'video_url', 'video_url': {'url': data_url}}
        else:
            # default to image_url for images and other types
            content_item = {'type': 'image_url', 'image_url': {'url': data_url}}

        messages = [
            {
                'role': 'user',
                'content': [
                    content_item,
                    {'type': 'text', 'text': prompt},
                ]
            }
        ]
    else:
        data = request.json or {}
        image_url = data.get('image_url')
        prompt = data.get('prompt', '用可爱的语言描述这张图片吧～')
        if not image_url:
            return jsonify({'error': 'missing image_url'}), 400

        messages = [
            {
                'role': 'user',
                'content': [
                    {'type': 'image_url', 'image_url': {'url': image_url}},
                    {'type': 'text', 'text': prompt},
                ]
            }
        ]

    # create client after we prepared messages
    client = create_client()

    try:
        completion = client.chat.completions.create(model="qwen-vl-plus", messages=messages)
    except Exception as e:
        return jsonify({"error": str(e)}), 500

    # Normalize the completion into a JSON-serializable string
    def serialize_completion(c):
        import json

        # If SDK provides a JSON dump, try to parse it and extract content
        try:
            if hasattr(c, 'model_dump_json'):
                dump = c.model_dump_json()
                try:
                    jd = json.loads(dump)
                    c = jd
                except Exception:
                    # keep original dump if not JSON
                    pass
        except Exception:
            pass

        # Helper to extract text from a message/content structure
        def extract_text_from_msg(msg):
            # msg can be str, dict, list, or object-like
            if msg is None:
                return None
            if isinstance(msg, str):
                return msg
            if isinstance(msg, dict):
                # common key: content may be string or list
                cont = msg.get('content') if 'content' in msg else msg.get('text')
                if isinstance(cont, str):
                    return cont
                if isinstance(cont, list):
                    parts = []
                    for it in cont:
                        if isinstance(it, dict):
                            parts.append(it.get('text') or it.get('content') or json.dumps(it, ensure_ascii=False))
                        else:
                            parts.append(str(it))
                    return '\n'.join(parts)
                # fallback to other textual fields
                return msg.get('text') or msg.get('answer')
            # object-like with attribute content
            if hasattr(msg, 'content'):
                cval = getattr(msg, 'content')
                return extract_text_from_msg(cval)
            if hasattr(msg, 'text'):
                return getattr(msg, 'text')
            return None

        # 1) OpenAI-like choices parsing (dict or SDK object)
        try:
            choices = None
            if isinstance(c, dict):
                choices = c.get('choices')
            elif hasattr(c, 'choices'):
                choices = getattr(c, 'choices')

            if choices and len(choices) > 0:
                first = choices[0]
                # first may be dict or object
                if isinstance(first, dict):
                    # message may be under 'message' key
                    msg = first.get('message') or first.get('content') or first.get('text')
                else:
                    msg = getattr(first, 'message', None) or getattr(first, 'content', None) or getattr(first, 'text', None)

                extracted = extract_text_from_msg(msg)
                if extracted:
                    return extracted

                # fallback: try to stringify first choice's text field
                if isinstance(first, dict):
                    return first.get('text') or json.dumps(first, ensure_ascii=False)
                try:
                    return str(first)
                except Exception:
                    pass
        except Exception:
            pass

        # 2) If c is a plain dict with top-level text
        if isinstance(c, dict):
            text = c.get('text') or c.get('response') or c.get('result')
            if isinstance(text, str):
                return text

        # 3) final fallback: stringify whole completion
        try:
            return str(c)
        except Exception:
            return '<unserializable completion>'

    text = serialize_completion(completion)
    return jsonify({"result": text})


@app.route("/robotics/analyze", methods=["POST"])
def robotics_analyze():
    """🎀 Hello Kitty的智能物体分析功能 🎀
    让Kitty帮你识别和分析图片中的可爱物品！
    请求格式:
      multipart/form-data: file=<image>, task=<可爱的任务描述>, mode=<point|box|both>
      或 JSON: {"image_url": <url 或 dataURL>, "task": "找到可爱的物品", "mode": "both"}
    返回: 物体坐标 + 可爱的关系描述 + Kitty的建议 💕
    """
    if GeminiRoboticsClient is None:
        return jsonify({"error": "Gemini Robotics 模块未加载或依赖未安装"}), 500

    mode = 'both'
    task = '帮Kitty找到图片中所有可爱的物品，用甜甜的语言描述它们～ 🎀✨'
    image_bytes = None

    if 'file' in request.files:
        file = request.files['file']
        task = request.form.get('task', task)
        mode = request.form.get('mode', mode)
        if file.filename == '':
            return jsonify({'error': 'no selected file'}), 400
        data_bytes = file.read()
        if not data_bytes:
            return jsonify({'error': 'empty file'}), 400
        image_bytes = data_bytes
    else:
        data = request.json or {}
        task = data.get('task', task)
        mode = data.get('mode', mode)
        image_url = data.get('image_url')
        if not image_url:
            return jsonify({'error': 'missing image_url'}), 400
        # 支持 dataURL 或 http(s)
        if image_url.startswith('data:'):
            header, b64data = image_url.split(',', 1)
            image_bytes = base64.b64decode(b64data)
        else:
            try:
                r = requests.get(image_url, timeout=15)
                r.raise_for_status()
                image_bytes = r.content
            except Exception as e:
                return jsonify({'error': f'下载图片失败: {e}'}), 400

    # 基础校验
    if not image_bytes:
        return jsonify({'error': 'no image data'}), 400

    # 调用 Gemini - 使用简化检测
    try:
        gr_client = GeminiRoboticsClient()
        
        # 常见物体查询列表
        common_queries = ["bread", "banana", "apple", "cup", "bowl", "plate", "bottle", "fork", "knife", "spoon", 
                         "starfruit", "orange", "lemon", "tomato", "carrot", "broccoli", "cheese", "meat"]
        
        result = gr_client.simple_detect_objects(image_bytes, common_queries)
        
        # 检查是否为演示模式
        if result.get('demo_mode'):
            # 为演示模式添加Hello Kitty风格的消息
            result['kitty_message'] = f"🎀 Kitty说：{result.get('message', '')} 让我们先用可爱的演示数据练习一下吧！ ✨"
        
        # 标注图片
        if annotate_image and result.get('objects'):
            try:
                annotated_bytes = annotate_image(image_bytes, result)
                # 将标注后的图片转换为base64
                annotated_b64 = base64.b64encode(annotated_bytes).decode('utf-8')
                result['annotated_image'] = f"data:image/jpeg;base64,{annotated_b64}"
            except Exception as ann_e:
                print(f"图片标注失败: {ann_e}")
                result['annotation_error'] = str(ann_e)
            
    except Exception as e:
        return jsonify({'error': f'model call failed: {e}'}), 500

    # 如果任务类似 "找到香蕉" 自动尝试定位
    auto_target = None
    for kw in ["香蕉", "banana"]:
        if kw in task:
            auto_target = kw
            break
    banana_info = None
    if auto_target and find_object:
        banana_info = find_object(result, 'banana')

    return jsonify({"data": result, "target": banana_info})


@app.route("/robotics/trajectory", methods=["POST"])
def robotics_trajectory():
    """🎪 Hello Kitty的轨迹规划功能 🎪
    使用以图像中心为原点(0,0)的机器人坐标系统！
    让Kitty帮你规划物体移动的可爱路径！
    
    坐标系统说明:
    - 原点(0,0): 图像中心
    - X轴: 右为正方向
    - Y轴: 下为正方向  
    - 坐标范围: -500 到 +500 (归一化单位)
    
    请求格式:
      multipart/form-data: file=<image>, start_object=<起始物体>, target_object=<目标物体>, points=<轨迹点数>
      或 JSON: {"image_url": <url>, "start_object": "红笔", "target_object": "整理器", "points": 15}
    返回: 以中心为原点的轨迹点序列 + 机器人操作建议 💕
    """
    if GeminiRoboticsClient is None:
        return jsonify({"error": "Gemini Robotics 模块未加载"}), 500

    start_object = '起始物品'
    target_object = '目标位置'
    points_count = 15
    image_bytes = None

    if 'file' in request.files:
        file = request.files['file']
        start_object = request.form.get('start_object', start_object)
        target_object = request.form.get('target_object', target_object)
        points_count = int(request.form.get('points', points_count))
        if file.filename == '':
            return jsonify({'error': 'no selected file'}), 400
        data_bytes = file.read()
        if not data_bytes:
            return jsonify({'error': 'empty file'}), 400
        image_bytes = data_bytes
    else:
        data = request.json or {}
        start_object = data.get('start_object', start_object)
        target_object = data.get('target_object', target_object)
        points_count = int(data.get('points', points_count))
        image_url = data.get('image_url')
        if not image_url:
            return jsonify({'error': 'missing image_url'}), 400
        # 支持 dataURL 或 http(s)
        if image_url.startswith('data:'):
            header, b64data = image_url.split(',', 1)
            image_bytes = base64.b64decode(b64data)
        else:
            try:
                r = requests.get(image_url, timeout=15)
                r.raise_for_status()
                image_bytes = r.content
            except Exception as e:
                return jsonify({'error': f'下载图片失败: {e}'}), 400

    if not image_bytes:
        return jsonify({'error': 'no image data'}), 400

    # 构建机器人轨迹规划提示
    task = f"""
    🤖 机器人轨迹规划任务 🤖
    
    坐标系统: 图像中心为原点(0,0)，右为+X，下为+Y，范围-500到+500
    
    任务: 规划从"{start_object}"到"{target_object}"的机器人移动轨迹
    
    分析要求:
    1. 识别起始物体"{start_object}"的精确位置和尺寸
    2. 识别目标位置"{target_object}"的位置和空间
    3. 分析路径上的障碍物和约束条件
    4. 生成{points_count}个轨迹点，确保路径平滑且安全
    5. 考虑机器人操作的物理限制
    
    轨迹要求:
    - 起点: 物体当前位置上方(避免碰撞)
    - 路径: 平滑弧线，避开障碍物
    - 终点: 目标位置上方，准备放置
    - 考虑物体尺寸，确保碰撞检测
    
    返回格式：
    [{{"point": [y, x], "label": "0-起始点", "height": "抓取高度"}}, 
     {{"point": [y, x], "label": "1-抬起", "height": "安全高度"}}, 
     {{"point": [y, x], "label": "2-移动中", "height": "运输高度"}}, ...]
    
    所有坐标使用0-1000归一化整数（后续自动转换为中心坐标系）。
    """

    try:
        gr_client = GeminiRoboticsClient()
        result = gr_client.analyze_image(image_bytes, task_text=task, detect_mode='point')
        
        # 格式化轨迹数据
        trajectory_data = {
            'trajectory': result.get('objects', []),
            'start_object': start_object,
            'target_object': target_object,
            'points_count': points_count,
            'kitty_advice': f"Kitty建议：这条从{start_object}到{target_object}的路径很优雅呢！记得要小心移动哦～ 💕"
        }
        
        return jsonify(trajectory_data)
        
    except Exception as e:
        return jsonify({'error': f'轨迹规划失败: {e}'}), 500


@app.route("/robotics/orchestration", methods=["POST"])
def robotics_orchestration():
    """🎭 Hello Kitty的任务编排功能 🎭
    让Kitty帮你将复杂任务分解为可爱的小步骤！
    请求格式:
      multipart/form-data: file=<image>, complex_task=<复杂任务描述>
      或 JSON: {"image_url": <url>, "complex_task": "整理桌面并打包午餐"}
    返回: 分步骤的任务计划 + Kitty的贴心建议 💕
    """
    if GeminiRoboticsClient is None:
        return jsonify({"error": "Gemini Robotics 模块未加载"}), 500

    complex_task = '整理和组织物品'
    image_bytes = None

    if 'file' in request.files:
        file = request.files['file']
        complex_task = request.form.get('complex_task', complex_task)
        if file.filename == '':
            return jsonify({'error': 'no selected file'}), 400
        data_bytes = file.read()
        if not data_bytes:
            return jsonify({'error': 'empty file'}), 400
        image_bytes = data_bytes
    else:
        data = request.json or {}
        complex_task = data.get('complex_task', complex_task)
        image_url = data.get('image_url')
        if not image_url:
            return jsonify({'error': 'missing image_url'}), 400
        # 支持 dataURL 或 http(s)
        if image_url.startswith('data:'):
            header, b64data = image_url.split(',', 1)
            image_bytes = base64.b64decode(b64data)
        else:
            try:
                r = requests.get(image_url, timeout=15)
                r.raise_for_status()
                image_bytes = r.content
            except Exception as e:
                return jsonify({'error': f'下载图片失败: {e}'}), 400

    if not image_bytes:
        return jsonify({'error': 'no image data'}), 400

    # 构建Kitty风格的任务编排提示
    task = f"""
    🎭 Kitty任务编排专家 🎭
    
    复杂任务："{complex_task}"
    
    请帮Kitty将这个复杂任务分解成简单可爱的步骤：
    
    1. 首先识别图片中的所有相关物品
    2. 分析完成任务需要的物品和位置
    3. 制定详细的步骤计划
    4. 为每个步骤指出需要操作的物品
    5. 给出贴心的执行建议
    
    返回格式：
    步骤1: [具体操作] - 需要物品：[物品列表]
    步骤2: [具体操作] - 需要物品：[物品列表]
    ...
    
    同时返回每个相关物品的位置：
    [{{"point": [y, x], "label": "物品名称"}}, ...]
    
    用Kitty可爱的语气，让任务执行变得轻松愉快～ 💕
    """

    try:
        gr_client = GeminiRoboticsClient()
        result = gr_client.analyze_image(image_bytes, task_text=task, detect_mode='both')
        
        # 格式化编排数据
        orchestration_data = {
            'complex_task': complex_task,
            'objects': result.get('objects', []),
            'relationships': result.get('relationships', []),
            'affordances': result.get('affordances', []),
            'kitty_plan': f"Kitty已经为您制定了完成'{complex_task}'的详细计划！按照这些可爱的步骤，一定能轻松完成任务哦～ 🎀✨"
        }
        
        return jsonify(orchestration_data)
        
    except Exception as e:
        return jsonify({'error': f'任务编排失败: {e}'}), 500


@app.route('/upload', methods=['POST'])
def upload():
    # accept multipart/form-data file field named 'file'
    if 'file' not in request.files:
        return jsonify({'error': 'no file part'}), 400
    file = request.files['file']
    if file.filename == '':
        return jsonify({'error': 'no selected file'}), 400

    # save locally with a safe UUID name
    ext = Path(file.filename).suffix or '.jpg'
    filename = f"{uuid.uuid4().hex}{ext}"
    save_path = UPLOAD_FOLDER / filename
    file.save(save_path)

    local_url = url_for('static', filename=f'uploads/{filename}', _external=True)

    # attempt to upload to transfer.sh to get a public URL reachable by the model service
    public_url = None
    try:
        with open(save_path, 'rb') as fh:
            r = requests.put(f'https://transfer.sh/{filename}', data=fh, timeout=30)
            if r.status_code in (200, 201):
                public_url = r.text.strip()
    except Exception:
        public_url = None

    result = {'local_url': local_url}
    if public_url:
        result['url'] = public_url
        result['public'] = True
    else:
        # fallback to local url if public upload failed
        result['url'] = local_url
        result['public'] = False

    return jsonify(result)



if __name__ == "__main__":
    port = int(os.environ.get('PORT', '5013'))
    debug = os.environ.get('FLASK_DEBUG', '1') not in ('0', 'False', 'false')
    app.run(host="0.0.0.0", port=port, debug=debug)
