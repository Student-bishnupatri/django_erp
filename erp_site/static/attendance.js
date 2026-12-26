

/* Attendance camera + GPS (used by templates/attendance.html).
   Flow: Open camera -> Take selfie (saved as JPEG text in a hidden field) -> Get location (GPS) -> Punch button becomes active.
   The browser only allows camera/GPS on HTTPS or localhost. */
document.addEventListener('DOMContentLoaded', () => {
  document.querySelectorAll('.attendance-form').forEach(form => {
    const $ = s => form.querySelector(s);
    const video = $('.camera-video'), canvas = $('.camera-canvas'), preview = $('.selfie-preview');
    const selfie = $('.selfie-data'), lat = $('[name=latitude]'), lon = $('[name=longitude]');
    const openB = $('.start-camera'), capB = $('.capture-selfie'), locB = $('.get-location'), sub = $('.attendance-submit');
    const msg = $('.camera-message'), lmsg = $('.location-message');
    let stream = null;
    const ready = () => { sub.disabled = !(selfie.value && lat.value && lon.value); };
    function getLoc() {
      if (!navigator.geolocation) { lmsg.textContent = 'Location not supported on this browser.'; return; }
      lmsg.textContent = 'Getting location...';
      navigator.geolocation.getCurrentPosition(p => {
        lat.value = p.coords.latitude; lon.value = p.coords.longitude;
        lmsg.textContent = 'Location captured.'; ready();
      }, e => { lmsg.textContent = 'Location error: ' + e.message; }, { enableHighAccuracy: true, timeout: 15000 });
    }
    openB.onclick = async () => {
      try {
        if (!navigator.mediaDevices?.getUserMedia) throw new Error('Camera needs HTTPS (or localhost).');
        stream = await navigator.mediaDevices.getUserMedia({ video: { facingMode: 'user' }, audio: false });
        video.srcObject = stream; video.hidden = false; capB.disabled = false; msg.textContent = 'Camera ready. Take your selfie.';
        if (!lat.value) getLoc();
      } catch (e) { msg.textContent = e.message || 'Camera permission denied.'; }
    };
    capB.onclick = () => {
      if (!stream || !video.videoWidth) { msg.textContent = 'Camera not ready.'; return; }
      const w = Math.min(video.videoWidth, 640), h = Math.round(video.videoHeight * w / video.videoWidth);
      canvas.width = w; canvas.height = h; canvas.getContext('2d').drawImage(video, 0, 0, w, h);
      selfie.value = canvas.toDataURL('image/jpeg', 0.75); preview.src = selfie.value; preview.hidden = false;
      stream.getTracks().forEach(t => t.stop()); stream = null; video.hidden = true; capB.disabled = true;
      msg.textContent = 'Selfie captured.'; ready();
    };
    locB.onclick = getLoc;
  });
});