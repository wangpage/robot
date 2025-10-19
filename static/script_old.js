document.addEventListener('DOMContentLoaded', () => {
  const fileInput = document.getElementById('fileInput');
  const preview = docum      } else {
        const result = await res.json();
        const data = result.data || result;

        // 显示标注图像
        if (result.annotated_image) {
          const annotationSection = document.getElementById('annotationSection');
          const annotatedImage = document.getElementById('annotatedImage');
          const annotationInfo = document.getElementById('annotationInfo');
          
          annotationSection.style.display = 'block';
          annotatedImage.src = result.annotated_image;
          
          if (data.objects && data.objects.length > 0) {
            let infoText = `🎯 检测到 ${data.objects.length} 个物体:\n`;
            data.objects.forEach((obj, i) => {
              infoText += `${i + 1}. ${obj.label} (${(obj.confidence * 100).toFixed(1)}%)\n`;
            });
            annotationInfo.textContent = infoText;
          }
        }

        let formattedResponse = '🤖 机器人物体检测结果 🤖\n\n';

        // 显示坐标系统信息
        if (data.coordinate_system) {
          formattedResponse += `📍 ${data.coordinate_system.description}\n`;
          formattedResponse += `🎯 原点: ${data.coordinate_system.origin}\n`;
          formattedResponse += `📐 坐标轴: ${data.coordinate_system.axes}\n`;
          formattedResponse += `📏 范围: ${data.coordinate_system.range}\n\n`;
        }

        if (data.objects && data.objects.length > 0) {
          formattedResponse += '🔍 检测到的物体：\n\n';yId('preview');
  const sendBtn = document.getElementById('sendBtn');
  const promptEl = document.getElementById('prompt');
  const responseEl = document.getElementById('response');
  const respTime = document.getElementById('respTime');

  // chip clicks
  document.querySelectorAll('.chips li:not(.robotics-chips li)').forEach(li => {
    li.addEventListener('click', () => {
      promptEl.value = li.textContent;
    });
  });

  // robotics chip clicks
  document.querySelectorAll('.robotics-chips li').forEach(li => {
    li.addEventListener('click', () => {
      const task = li.dataset.task || li.textContent;
      triggerRoboticsAnalysis(task);
    });
  });

  fileInput && fileInput.addEventListener('change', (ev) => {
    const f = ev.target.files && ev.target.files[0];
    if (!f) return;
    preview.src = URL.createObjectURL(f);
    preview._pendingFile = f;
  });

  // Camera controls
  const startCamBtn = document.getElementById('startCamBtn');
  const stopCamBtn = document.getElementById('stopCamBtn');
  const captureBtn = document.getElementById('captureBtn');
  const video = document.getElementById('videoStream');
  let stream = null;

  async function startCamera() {
    try {
      stream = await navigator.mediaDevices.getUserMedia({ video: true, audio: false });
      video.srcObject = stream;
      video.style.display = 'block';
      preview.style.display = 'none';
      startCamBtn.style.display = 'none';
      stopCamBtn.style.display = 'inline-block';
      captureBtn.disabled = false;
    } catch (e) {
      alert('无法打开Kitty摄像头：' + e.message + ' 😿');
    }
  }

  function stopCamera() {
    if (stream) {
      stream.getTracks().forEach(t => t.stop());
      stream = null;
    }
    video.srcObject = null;
    video.style.display = 'none';
    preview.style.display = 'block';
    startCamBtn.style.display = 'inline-block';
    stopCamBtn.style.display = 'none';
    captureBtn.disabled = true;
  }

  function capturePhoto() {
    return new Promise((resolve, reject) => {
      if (!stream) return reject(new Error('no camera stream'));
      try {
        const track = stream.getVideoTracks()[0];
        const settings = track.getSettings();
        const w = settings.width || video.videoWidth || 640;
        const h = settings.height || video.videoHeight || 480;
        const canvas = document.createElement('canvas');
        canvas.width = w;
        canvas.height = h;
        const ctx = canvas.getContext('2d');
        ctx.drawImage(video, 0, 0, w, h);
        canvas.toBlob((blob) => {
          if (!blob) return reject(new Error('capture failed'));
          const imgUrl = URL.createObjectURL(blob);
          preview.src = imgUrl;
          const file = new File([blob], 'capture.png', { type: 'image/png' });
          preview._pendingFile = file;
          // stop camera after capture (optional)
          stopCamera();
          resolve(file);
        }, 'image/png');
      } catch (e) {
        reject(e);
      }
    });
  }

  startCamBtn && startCamBtn.addEventListener('click', startCamera);
  stopCamBtn && stopCamBtn.addEventListener('click', stopCamera);
  captureBtn && captureBtn.addEventListener('click', capturePhoto);

  // Robotics analysis function
  const roboticsBtn = document.getElementById('roboticsBtn');

  async function triggerRoboticsAnalysis(task) {
    responseEl.textContent = 'Kitty正在进行智能分析... 🔍✨';

    try {
      // if camera stream is active, auto-capture first
      if (stream) {
        try {
          await capturePhoto();
        } catch (e) {
          console.warn('auto-capture failed:', e);
        }
      }

      let res;
      if (preview && preview._pendingFile) {
        const form = new FormData();
        form.append('file', preview._pendingFile, preview._pendingFile.name || 'upload');
        form.append('task', task);
        form.append('mode', 'both');
        res = await fetch('/robotics/analyze', { method: 'POST', body: form });
      } else {
        res = await fetch('/robotics/analyze', {
          method: 'POST',
          headers: { 'Content-Type': 'application/json' },
          body: JSON.stringify({
            image_url: preview.src,
            task: task,
            mode: 'both'
          })
        });
      }

      if (!res.ok) {
        const text = await res.text();
        responseEl.textContent = '🤖 物体检测遇到问题: ' + (text || res.statusText);
      } else {
        const result = await res.json();
        const data = result.data || result;

        // 显示标注图像
        if (result.annotated_image) {
          const annotationSection = document.getElementById('annotationSection');
          const annotatedImage = document.getElementById('annotatedImage');
          const annotationInfo = document.getElementById('annotationInfo');
          
          annotationSection.style.display = 'block';
          annotatedImage.src = result.annotated_image;
          
          if (data.objects && data.objects.length > 0) {
            let infoText = `🎯 检测到 ${data.objects.length} 个物体:\n`;
            data.objects.forEach((obj, i) => {
              infoText += `${i + 1}. ${obj.label} (${(obj.confidence * 100).toFixed(1)}%)\n`;
            });
            annotationInfo.textContent = infoText;
          }
        }

        let formattedResponse = '🤖 机器人物体检测结果 🤖\n\n';

        if (data.objects && data.objects.length > 0) {
          formattedResponse += '🔍 检测到的物体：\n\n';
          data.objects.forEach((obj, i) => {
            formattedResponse += `${obj.id + 1}. ${obj.label}\n`;

            // 显示机器人坐标系位置 (中心为原点)
            if (obj.robot_position) {
              const [x, y] = obj.robot_position;
              formattedResponse += `   🤖 机器人坐标: (${x.toFixed(1)}, ${y.toFixed(1)})\n`;
            }

            formattedResponse += `\n`;
          });
        }

        if (data.relationships && data.relationships.length > 0) {
          formattedResponse += '\n💕 物品关系分析：\n';
          data.relationships.forEach(rel => {
            formattedResponse += `• ${rel}\n`;
          });
        }

        if (data.affordances && data.affordances.length > 0) {
          formattedResponse += '\n✨ Kitty的建议：\n';
          data.affordances.forEach(aff => {
            formattedResponse += `• ${aff}\n`;
          });
        }

        responseEl.textContent = formattedResponse || JSON.stringify(data, null, 2);
        respTime.textContent = new Date().toLocaleTimeString();
      }
    } catch (err) {
      responseEl.textContent = 'Kitty分析失败了 😿: ' + err;
    }
  }

    try {
      // if camera stream is active, auto-capture first
      if (stream) {
        try {
          await capturePhoto();
        } catch (e) {
          console.warn('auto-capture failed:', e);
        }
      }

      let res;
      if (preview && preview._pendingFile) {
        const form = new FormData();
        form.append('file', preview._pendingFile, preview._pendingFile.name || 'upload');
        form.append('task', task);
        form.append('mode', 'both');
        res = await fetch('/robotics/analyze', { method: 'POST', body: form });
      } else {
        res = await fetch('/robotics/analyze', {
          method: 'POST',
          headers: { 'Content-Type': 'application/json' },
          body: JSON.stringify({
            image_url: preview.src,
            task: task,
            mode: 'both'
          })
        });
      }

      if (!res.ok) {
        const text = await res.text();
        responseEl.textContent = '🤖 物体检测遇到问题: ' + (text || res.statusText);
      } else {
        const data = await res.json();

        let formattedResponse = '🤖 机器人物体检测结果 🤖\n\n';

        // 显示坐标系统信息
        if (data.coordinate_system) {
          formattedResponse += `📍 ${data.coordinate_system.description}\n`;
          formattedResponse += `🎯 原点: ${data.coordinate_system.origin}\n`;
          formattedResponse += `📐 坐标轴: ${data.coordinate_system.axes}\n`;
          formattedResponse += `📏 范围: ${data.coordinate_system.range}\n\n`;
        }

        if (data.objects && data.objects.length > 0) {
          formattedResponse += '� 检测到的物体：\n\n';
          data.objects.forEach((obj, i) => {
            formattedResponse += `${obj.id + 1}. ${obj.label}\n`;

            // 显示机器人坐标系位置 (中心为原点)
            if (obj.robot_position) {
              const [x, y] = obj.robot_position;
              formattedResponse += `   🤖 机器人坐标: (${x.toFixed(1)}, ${y.toFixed(1)})\n`;
            }

            // 显示物体尺寸信息
            if (obj.size_normalized) {
              const [w, h] = obj.size_normalized;
              formattedResponse += `   📏 物体尺寸: ${w.toFixed(1)} × ${h.toFixed(1)}\n`;
            }

            // 显示像素位置作为参考
            if (obj.robot_position_pixels) {
              const [x_px, y_px] = obj.robot_position_pixels;
              formattedResponse += `   📐 像素偏移: (${Math.round(x_px)}px, ${Math.round(y_px)}px)\n`;
            }

            formattedResponse += `\n`;
          });
        }

        if (data.relationships && data.relationships.length > 0) {
          formattedResponse += '\n💕 物品关系分析：\n';
          data.relationships.forEach(rel => {
            formattedResponse += `• ${rel}\n`;
          });
        }

        if (data.affordances && data.affordances.length > 0) {
          formattedResponse += '\n✨ Kitty的建议：\n';
          data.affordances.forEach(aff => {
            formattedResponse += `• ${aff}\n`;
          });
        }

        responseEl.textContent = formattedResponse || JSON.stringify(data, null, 2);
        respTime.textContent = new Date().toLocaleTimeString();
      }
    } catch (err) {
      responseEl.textContent = 'Kitty分析失败了 😿: ' + err;
    }
  }

  roboticsBtn && roboticsBtn.addEventListener('click', () => {
    const defaultTask = 'Kitty想要分析这张图片中的所有物品，请用可爱的语言描述它们的位置和关系～ 🎀';
    triggerRoboticsAnalysis(defaultTask);
  });

  // Trajectory planning function
  const trajectoryBtn = document.getElementById('trajectoryBtn');

  async function triggerTrajectoryPlanning() {
    const startObj = prompt('🤖 机器人轨迹规划\n请输入起始物体名称（如：红笔）', '红笔');
    const targetObj = prompt('🤖 机器人轨迹规划\n请输入目标物体名称（如：整理器）', '整理器');

    if (!startObj || !targetObj) {
      alert('🤖 机器人需要知道起始和目标物体才能规划路径！');
      return;
    }

    responseEl.textContent = `🤖 机器人正在规划从"${startObj}"到"${targetObj}"的移动轨迹...\n📍 坐标系统: 图像中心为原点(0,0)\n� 等待轨迹计算中... ✨`;

    try {
      // if camera stream is active, auto-capture first
      if (stream) {
        try {
          await capturePhoto();
        } catch (e) {
          console.warn('auto-capture failed:', e);
        }
      }

      let res;
      if (preview && preview._pendingFile) {
        const form = new FormData();
        form.append('file', preview._pendingFile, preview._pendingFile.name || 'upload');
        form.append('start_object', startObj);
        form.append('target_object', targetObj);
        form.append('points', '15');
        res = await fetch('/robotics/trajectory', { method: 'POST', body: form });
      } else {
        res = await fetch('/robotics/trajectory', {
          method: 'POST',
          headers: { 'Content-Type': 'application/json' },
          body: JSON.stringify({
            image_url: preview.src,
            start_object: startObj,
            target_object: targetObj,
            points: 15
          })
        });
      }

      if (!res.ok) {
        const text = await res.text();
        responseEl.textContent = '🤖 轨迹规划遇到问题: ' + (text || res.statusText);
      } else {
        const data = await res.json();
        let formattedResponse = `🤖 机器人轨迹规划结果 🤖\n\n`;
        formattedResponse += `📍 坐标系统: 图像中心为原点(0,0)\n`;
        formattedResponse += `📏 坐标范围: [-500, +500] 归一化单位\n`;
        formattedResponse += `🎯 起始物体: ${data.start_object}\n`;
        formattedResponse += `🏁 目标物体: ${data.target_object}\n\n`;

        if (data.trajectory && data.trajectory.length > 0) {
          formattedResponse += '🛤️ 机器人移动轨迹：\n';
          data.trajectory.forEach((point, i) => {
            formattedResponse += `${i}. ${point.label || `路径点${i}`}\n`;

            // 显示机器人坐标系坐标 (以中心为原点)
            if (point.robot_position) {
              const [x, y] = point.robot_position;
              formattedResponse += `   🎯 机器人坐标: (${x.toFixed(1)}, ${y.toFixed(1)})\n`;
            }

            // 显示像素坐标作为参考
            if (point.robot_position_pixels) {
              const [x_px, y_px] = point.robot_position_pixels;
              formattedResponse += `   📐 像素偏移: (${Math.round(x_px)}px, ${Math.round(y_px)}px)\n`;
            }

            // 显示高度信息(如果有)
            if (point.height) {
              formattedResponse += `   📏 操作高度: ${point.height}\n`;
            }
            formattedResponse += `\n`;
          });
        }

        if (data.kitty_advice) {
          formattedResponse += `� 机器人操作建议: ${data.kitty_advice}\n`;
        }

        responseEl.textContent = formattedResponse;
        respTime.textContent = new Date().toLocaleTimeString();
      }
    } catch (err) {
      responseEl.textContent = 'Kitty轨迹规划失败了 😿: ' + err;
    }
  }

  trajectoryBtn && trajectoryBtn.addEventListener('click', triggerTrajectoryPlanning);

  // Task orchestration function
  const orchestrationBtn = document.getElementById('orchestrationBtn');

  async function triggerTaskOrchestration() {
    const complexTask = prompt('请描述您想要完成的复杂任务（如：整理桌面并打包午餐）', '整理桌面');

    if (!complexTask) {
      alert('Kitty需要知道要完成什么任务才能制定计划哦～ 🎭');
      return;
    }

    responseEl.textContent = 'Kitty正在制定详细的任务计划... 🎭✨';

    try {
      // if camera stream is active, auto-capture first
      if (stream) {
        try {
          await capturePhoto();
        } catch (e) {
          console.warn('auto-capture failed:', e);
        }
      }

      let res;
      if (preview && preview._pendingFile) {
        const form = new FormData();
        form.append('file', preview._pendingFile, preview._pendingFile.name || 'upload');
        form.append('complex_task', complexTask);
        res = await fetch('/robotics/orchestration', { method: 'POST', body: form });
      } else {
        res = await fetch('/robotics/orchestration', {
          method: 'POST',
          headers: { 'Content-Type': 'application/json' },
          body: JSON.stringify({
            image_url: preview.src,
            complex_task: complexTask
          })
        });
      }

      if (!res.ok) {
        const text = await res.text();
        responseEl.textContent = 'Kitty任务编排遇到问题啦 😿: ' + (text || res.statusText);
      } else {
        const data = await res.json();
        let formattedResponse = `🎭 Kitty的任务编排计划 🎭\n\n`;
        formattedResponse += `任务: ${data.complex_task}\n\n`;

        if (data.objects && data.objects.length > 0) {
          formattedResponse += '🎯 相关物品：\n';
          data.objects.forEach((obj, i) => {
            formattedResponse += `• ${obj.label}\n`;
          });
          formattedResponse += '\n';
        }

        if (data.relationships && data.relationships.length > 0) {
          formattedResponse += '🔗 物品关系：\n';
          data.relationships.forEach(rel => {
            formattedResponse += `• ${rel}\n`;
          });
          formattedResponse += '\n';
        }

        if (data.affordances && data.affordances.length > 0) {
          formattedResponse += '✨ 执行步骤：\n';
          data.affordances.forEach(step => {
            formattedResponse += `• ${step}\n`;
          });
          formattedResponse += '\n';
        }

        if (data.kitty_plan) {
          formattedResponse += `💕 ${data.kitty_plan}\n`;
        }

        responseEl.textContent = formattedResponse;
        respTime.textContent = new Date().toLocaleTimeString();
      }
    } catch (err) {
      responseEl.textContent = 'Kitty任务编排失败了 😿: ' + err;
    }
  }

  orchestrationBtn && orchestrationBtn.addEventListener('click', triggerTaskOrchestration);

  sendBtn && sendBtn.addEventListener('click', async () => {
    responseEl.textContent = 'Kitty正在思考中... 🤔✨';
    const prompt = (promptEl && promptEl.value) || '';
    try {
      // if camera stream is active, auto-capture first
      if (stream) {
        try {
          await capturePhoto();
        } catch (e) {
          console.warn('auto-capture failed:', e);
        }
      }

      let res;
      if (preview && preview._pendingFile) {
        const form = new FormData();
        form.append('file', preview._pendingFile, preview._pendingFile.name || 'upload');
        form.append('prompt', prompt);
        res = await fetch('/analyze', { method: 'POST', body: form });
      } else {
        res = await fetch('/analyze', {
          method: 'POST', headers: { 'Content-Type': 'application/json' },
          body: JSON.stringify({ image_url: preview.src, prompt })
        });
      }

      if (!res.ok) {
        const text = await res.text();
        responseEl.textContent = 'Kitty遇到错误啦 😿: ' + (text || res.statusText);
      } else {
        const data = await res.json();
        responseEl.textContent = data.result || JSON.stringify(data, null, 2);
        respTime.textContent = new Date().toLocaleTimeString();
      }
    } catch (err) {
      responseEl.textContent = 'Kitty请求失败了 😿: ' + err;
    }
  });
});
