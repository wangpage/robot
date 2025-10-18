document.addEventListener('DOMContentLoaded', () => {
  const fileInput = document.getElementById('fileInput');
  const preview = document.getElementById('preview');
  const sendBtn = document.getElementById('sendBtn');
  const promptEl = document.getElementById('prompt');
  const responseEl = document.getElementById('response');
  const respTime = document.getElementById('respTime');

  // chip clicks
  document.querySelectorAll('.chips li').forEach(li => {
    li.addEventListener('click', () => {
      promptEl.value = li.textContent;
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
      alert('无法打开摄像头：' + e.message);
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

  sendBtn && sendBtn.addEventListener('click', async () => {
    responseEl.textContent = 'Sending...';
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
        responseEl.textContent = 'Error: ' + (text || res.statusText);
      } else {
        const data = await res.json();
        responseEl.textContent = data.result || JSON.stringify(data, null, 2);
        respTime.textContent = new Date().toLocaleTimeString();
      }
    } catch (err) {
      responseEl.textContent = 'Request failed: ' + err;
    }
  });
});
