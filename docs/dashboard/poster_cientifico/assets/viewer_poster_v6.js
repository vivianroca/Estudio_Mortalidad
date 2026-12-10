(() => {
  const poster = document.getElementById('poster');
  const frame = document.getElementById('poster-frame');
  const stage = document.getElementById('poster-stage');
  const zoomLabel = document.getElementById('zoom-label');
  const title = document.getElementById('poster-title');
  let scale = 1;
  const minScale = 0.25;
  const maxScale = 2.5;

  function setScale(next) {
    scale = Math.max(minScale, Math.min(maxScale, next));
    const width = poster.offsetWidth * scale;
    const height = poster.offsetHeight * scale;
    poster.style.transform = `scale(${scale})`;
    stage.style.width = `${width}px`;
    stage.style.height = `${height}px`;
    zoomLabel.value = `${Math.round(scale * 100)}%`;
    zoomLabel.textContent = `${Math.round(scale * 100)}%`;
  }

  function fitToFrame() {
    const availableWidth = Math.max(100, frame.clientWidth - 24);
    const availableHeight = Math.max(100, frame.clientHeight - 24);
    setScale(Math.min(1, availableWidth / poster.offsetWidth, availableHeight / poster.offsetHeight));
    frame.scrollTo({ top: 0, left: 0, behavior: 'instant' });
  }

  async function fitTitle() {
    if (!title) return;
    await document.fonts.load('700 75pt "Source Sans 3"');
    const canvas = document.createElement('canvas');
    const context = canvas.getContext('2d');
    const available = title.parentElement.clientWidth * 0.995;
    let sizePt = 75;
    context.font = `700 ${sizePt * 96 / 72}px "Source Sans 3"`;
    while (sizePt > 65 && context.measureText(title.textContent.trim()).width > available) {
      sizePt -= 0.25;
      context.font = `700 ${sizePt * 96 / 72}px "Source Sans 3"`;
    }
    title.style.fontSize = `${sizePt}pt`;
    const range = document.createRange();
    range.selectNodeContents(title);
    while (sizePt > 65 && range.getBoundingClientRect().width > title.clientWidth) {
      sizePt -= 0.25;
      title.style.fontSize = `${sizePt}pt`;
    }
    title.dataset.fittedFontSize = `${sizePt}pt`;
  }

  // Apply a first-fit immediately; recalculate after fonts and figure assets load.
  fitToFrame();
  document.getElementById('fit-view').addEventListener('click', fitToFrame);
  document.getElementById('zoom-in').addEventListener('click', () => setScale(scale * 1.1));
  document.getElementById('zoom-out').addEventListener('click', () => setScale(scale / 1.1));
  document.getElementById('zoom-reset').addEventListener('click', () => setScale(1));
  window.addEventListener('resize', fitToFrame);

  Promise.all([document.fonts.ready, ...Array.from(poster.querySelectorAll('img')).map(img =>
    img.complete ? Promise.resolve() : new Promise(resolve => {
      img.addEventListener('load', resolve, { once: true });
      img.addEventListener('error', resolve, { once: true });
    }))]).then(async () => {
    await fitTitle();
    requestAnimationFrame(fitToFrame);
  });
})();
