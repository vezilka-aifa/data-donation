const BUFFER_SIZE = 2048;
export function createAnalyser(stream) {
  const AudioContextCtor = window.AudioContext || window.webkitAudioContext;
  const audioCtx = new AudioContextCtor();
  const analyser = audioCtx.createAnalyser();
  analyser.fftSize = BUFFER_SIZE;
  const source = audioCtx.createMediaStreamSource(stream);
  source.connect(analyser);
  return { audioCtx, analyser, source };
}

export function drawWave(ctx, analyser, canvas) {
  const { width: w, height: h } = canvas;
  const dataArray = new Uint8Array(analyser.fftSize);

  ctx.lineWidth = 2;
  ctx.strokeStyle = "green";

  const draw = () => {
    ctx.clearRect(0, 0, w, h);
    analyser.getByteTimeDomainData(dataArray);
    ctx.beginPath();

    const sliceWidth = w / analyser.fftSize;
    let x = 0;

    for (let i = 0; i < analyser.fftSize; i++) {
      const y = (dataArray[i] / 128.0 * h) / 2;
      i === 0 ? ctx.moveTo(x, y) : ctx.lineTo(x, y);
      x += sliceWidth;
    }

    ctx.stroke();
    return requestAnimationFrame(draw);
  };

  return draw();
}