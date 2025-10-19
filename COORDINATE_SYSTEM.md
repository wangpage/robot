# 🤖 Hello Kitty智能机器人坐标系统说明

## 📍 坐标系统概览

### 🎯 机器人坐标系 (Robot Coordinate System)
- **原点位置**: 图像中心 (0, 0)
- **X轴方向**: 右为正方向 (+X)
- **Y轴方向**: 下为正方向 (+Y)
- **坐标范围**: -500 到 +500 (归一化单位)

### 📐 坐标系统对比

| 坐标系统       | 原点位置 | X轴方向 | Y轴方向 | 范围       | 用途       |
| -------------- | -------- | ------- | ------- | ---------- | ---------- |
| Gemini原始坐标 | 左上角   | 右(+)   | 下(+)   | 0-1000     | AI模型输出 |
| 机器人坐标     | 图像中心 | 右(+)   | 下(+)   | -500到+500 | 机器人操作 |
| 像素坐标       | 左上角   | 右(+)   | 下(+)   | 0-图像尺寸 | 图像处理   |

## 🎯 功能特性

### 1. 物体检测 (`/robotics/analyze`)
- ✅ 精确识别物体位置
- ✅ 返回机器人友好坐标
- ✅ 提供物体尺寸信息
- ✅ 分析空间关系

### 2. 轨迹规划 (`/robotics/trajectory`)
- ✅ 以中心为原点的路径点
- ✅ 考虑物体尺寸的碰撞检测
- ✅ 平滑的机器人移动轨迹
- ✅ 高度信息用于3D操作

### 3. 任务编排 (`/robotics/orchestration`)
- ✅ 多步骤任务分解
- ✅ 物体依赖关系分析
- ✅ 机器人操作序列
- ✅ 碰撞风险评估

## 📊 坐标转换公式

### Gemini坐标 → 机器人坐标
```
机器人X = Gemini_X - 500
机器人Y = Gemini_Y - 500
```

### 机器人坐标 → 像素坐标  
```
像素X = (机器人X + 500) / 1000 * 图像宽度
像素Y = (机器人Y + 500) / 1000 * 图像高度
```

## 🎮 使用示例

### 物体检测示例
```javascript
// 发送请求
POST /robotics/analyze
{
  "image_url": "data:image/jpeg;base64,...",
  "task": "检测桌面上的物品",
  "mode": "both"
}

// 响应格式
{
  "coordinate_system": {
    "description": "Robot-friendly coordinate system with image center as origin (0,0)",
    "origin": "Image center",
    "axes": "X-right(+), Y-down(+)",
    "range": "[-500, +500] normalized units"
  },
  "objects": [
    {
      "id": 0,
      "label": "红色杯子",
      "robot_position": [120.5, -45.2],  // 机器人坐标
      "size_normalized": [45.0, 67.8],    // 物体尺寸
      "robot_position_pixels": [241, 91]  // 像素偏移
    }
  ]
}
```

### 轨迹规划示例
```javascript  
// 发送请求
POST /robotics/trajectory
{
  "image_url": "data:image/jpeg;base64,...",
  "start_object": "红笔",
  "target_object": "整理器",
  "points": 15
}

// 响应格式
{
  "trajectory": [
    {
      "point": [350, 620],           // 原始Gemini坐标
      "robot_position": [-150, 120], // 机器人坐标
      "label": "0-起始点",
      "height": "抓取高度"
    }
  ]
}
```

## 🚀 使用方法

1. 打开浏览器访问: http://127.0.0.1:5013
2. 上传图片或开启摄像头
3. 点击相应的机器人功能按钮：
   - 🎯 **Kitty物体检测**: 检测并定位物体
   - 🎪 **轨迹规划**: 规划移动路径  
   - 🎭 **任务编排**: 复杂任务分解

## ⚠️ 注意事项

1. **坐标系一致性**: 所有机器人操作都使用统一的中心原点坐标系
2. **尺寸考虑**: 轨迹规划会考虑物体尺寸避免碰撞
3. **精度要求**: 坐标精度为0.1个归一化单位
4. **环境变量**: 需要设置 `GOOGLE_GENAI_API_KEY` 环境变量

## 🔧 技术实现

- **后端**: Flask + Gemini Robotics-ER 1.5 API
- **前端**: 原生JavaScript + Hello Kitty UI主题
- **坐标转换**: Python自动处理坐标系统转换
- **实时反馈**: WebSocket实时坐标更新

## 📈 性能优化

- 坐标转换在服务器端完成，减少客户端计算
- 批量物体检测，提高效率
- 缓存机制减少API调用
- 响应式UI适配不同设备