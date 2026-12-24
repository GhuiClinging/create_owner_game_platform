const surface = document.querySelector('canvas');
const brush = surface.getContext('2d');
const waves = [];

function resize() {
  const scale = Math.min(devicePixelRatio, 2);
  surface.width = innerWidth * scale;
  surface.height = innerHeight * scale;
  surface.style.width = innerWidth + 'px';
  surface.style.height = innerHeight + 'px';
  brush.setTransform(scale, 0, 0, scale, 0, 0);
}
resize();
window.addEventListener('resize', resize);

function ripple(x, y) {
  waves.push({ x, y, time: performance.now() });
  if (waves.length > 48) waves.shift();
}

surface.onpointerdown = event => {
  surface.setPointerCapture(event.pointerId);
  ripple(event.clientX, event.clientY);
};
surface.onpointermove = event => {
  if (!surface.hasPointerCapture(event.pointerId)) return;
  const last = waves.at(-1);
  if (!last || Math.hypot(event.clientX - last.x, event.clientY - last.y) > 26)
    ripple(event.clientX, event.clientY);
};
document.querySelector('button').onclick = () => { waves.length = 0; };

function draw(now) {
  brush.clearRect(0, 0, innerWidth, innerHeight);
  while (waves.length && now - waves[0].time > 2700) waves.shift();
  brush.globalCompositeOperation = 'lighter';
  for (const wave of waves) {
    const age = Math.max(0, now - wave.time) / 1000;
    for (let i = 0; i < 4; i++) {
      const radius = 8 + 108 * age - 18 * i;
      if (radius < 1) break;
      brush.globalAlpha = (1 - age / 2.7) ** 2 / (1 + i * .4);
      brush.strokeStyle = i === 0 ? '#ffe3a2' : '#76e2db';
      brush.lineWidth = 2.5 - i * .45;
      brush.beginPath();
      brush.ellipse(wave.x, wave.y, radius, radius * .76, 0, 0, 2 * Math.PI);
      brush.stroke();
    }
  }
  requestAnimationFrame(draw);
}
requestAnimationFrame(draw);
