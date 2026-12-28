/* Attendance camera + GPS (used by templates/attendance.html).
   Flow: Open camera -> Take selfie (saved as JPEG text in a hidden field) -> Get location (GPS) -> Punch button becomes active.
   The browser only allows camera/GPS on HTTPS or localhost. */
document.addEventListener('DOMContentLoaded', () => {
  document.querySelectorAll('.attendance-form').forEach(form => {
    const $ = s => form.querySelector(s);
    const video = $('.camera-video'), canvas = $('.camera-canvas'), preview = $('.selfie-preview');
    const selfie = $('.selfie-data'), lat = $('[name=latitude]'), lon = $('[name=longitude]');
    const addrInput = $('[name=address]');
    const openB = $('.start-camera'), capB = $('.capture-selfie'), locB = $('.get-location'), sub = $('.attendance-submit');
    const msg = $('.camera-message'), lmsg = $('.location-message');
    let stream = null;

    const ready = () => {
      if (sub) sub.disabled = !(selfie?.value && lat?.value && lon?.value);
    };

    async function previewAddress(la, lo) {
      try {
        const url = `https://nominatim.openstreetmap.org/reverse?lat=${encodeURIComponent(la)}&lon=${encodeURIComponent(lo)}&format=jsonv2&zoom=18&addressdetails=1`;
        const res = await fetch(url, { headers: { 'Accept-Language': 'en' } });
        if (!res.ok) return;
        const data = await res.json();
        const a = data.address || {};
        const parts = [
          data.name || a.amenity || a.building || a.house_number,
          a.road || a.pedestrian || a.neighbourhood,
          a.suburb || a.quarter || a.residential,
          a.city || a.town || a.village || a.county,
          a.state_district,
          a.state,
          a.postcode,
          a.country,
        ].filter((v, i, arr) => v && arr.findIndex(x => String(x).toLowerCase() === String(v).toLowerCase()) === i);
        const text = (parts.join(', ') || data.display_name || '').trim();
        if (text) {
          if (addrInput) addrInput.value = text;
          if (lmsg) lmsg.textContent = text;
        }
      } catch (_) {
        // Backend _reverse_geocode_safe will still resolve on submit.
      }
    }

    function requestPosition(highAccuracy, onSuccess, onFail) {
      navigator.geolocation.getCurrentPosition(
        onSuccess,
        onFail,
        { enableHighAccuracy: highAccuracy, timeout: highAccuracy ? 15000 : 10000, maximumAge: 0 }
      );
    }

    function getLoc() {
      if (!navigator.geolocation) {
        if (lmsg) lmsg.textContent = 'Location not supported on this browser.';
        return;
      }
      if (lmsg) lmsg.textContent = 'Getting location...';

      const handleSuccess = p => {
        const la = p.coords.latitude;
        const lo = p.coords.longitude;
        if (lat) lat.value = la;
        if (lon) lon.value = lo;
        if (lmsg) lmsg.textContent = `Location captured (${la.toFixed(5)}, ${lo.toFixed(5)}). Resolving address...`;
        ready();
        previewAddress(la, lo);
      };

      requestPosition(true, handleSuccess, e => {
        if (e.code === e.PERMISSION_DENIED) {
          if (lmsg) lmsg.textContent = 'Location permission denied. Please allow GPS in browser settings.';
          return;
        }
        requestPosition(false, handleSuccess, e2 => {
          if (lmsg) lmsg.textContent = 'Location error: ' + (e2.message || e.message);
        });
      });
    }

    if (openB) {
      openB.onclick = async () => {
        try {
          if (!navigator.mediaDevices?.getUserMedia) throw new Error('Camera needs HTTPS (or localhost).');
          stream = await navigator.mediaDevices.getUserMedia({ video: { facingMode: 'user' }, audio: false });
          if (video) { video.srcObject = stream; video.hidden = false; }
          if (capB) capB.disabled = false;
          if (msg) msg.textContent = 'Camera ready. Take your selfie.';
          if (!lat?.value) getLoc();
        } catch (e) {
          if (msg) msg.textContent = e.message || 'Camera permission denied.';
        }
      };
    }

    if (capB) {
      capB.onclick = () => {
        if (!stream || !video?.videoWidth) {
          if (msg) msg.textContent = 'Camera not ready.';
          return;
        }
        const w = Math.min(video.videoWidth, 640), h = Math.round(video.videoHeight * w / video.videoWidth);
        canvas.width = w;
        canvas.height = h;
        canvas.getContext('2d').drawImage(video, 0, 0, w, h);
        const dataUrl = canvas.toDataURL('image/jpeg', 0.75);
        if (selfie) selfie.value = dataUrl;
        if (preview) { preview.src = dataUrl; preview.hidden = false; }
        stream.getTracks().forEach(t => t.stop());
        stream = null;
        video.hidden = true;
        capB.disabled = true;
        if (msg) msg.textContent = 'Selfie captured.';
        ready();
      };
    }

    if (locB) locB.onclick = getLoc;
    ready();
  });
});