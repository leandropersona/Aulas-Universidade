import { PdfViewer } from "/static/js/pdf_viewer.js";

const status = document.querySelector("#projector-status");
const fullscreenButton = document.querySelector("#fullscreen");
let page = 1;
const viewer = new PdfViewer(document.querySelector("#pdf-viewer"));

async function openPresentation(version, nextPage) {
  page = nextPage;
  try {
    await viewer.load(version);
    await viewer.show(page);
    status.textContent = "";
  } catch {
    status.textContent = "Não foi possível carregar a apresentação.";
  }
}

async function toggleFullscreen() {
  try {
    if (document.fullscreenElement) await document.exitFullscreen();
    else await document.documentElement.requestFullscreen();
  } catch {
    status.textContent = "O navegador não permitiu ativar a tela cheia.";
  }
}

fullscreenButton.addEventListener("click", toggleFullscreen);
document.addEventListener("fullscreenchange", () => {
  fullscreenButton.textContent = document.fullscreenElement ? "Sair da tela cheia" : "Tela cheia";
  viewer.show(page);
});
document.addEventListener("keydown", event => {
  if (event.key.toLowerCase() === "f" && !event.ctrlKey && !event.metaKey && !event.altKey) {
    event.preventDefault();
    toggleFullscreen();
  }
});

function connect() {
  const ws = new WebSocket(`${location.protocol === "https:" ? "wss" : "ws"}://${location.host}/ws/student`);
  ws.onmessage = async event => {
    const data = JSON.parse(event.data);
    if (data.type === "state") {
      if (data.has_pdf) await openPresentation(data.version, data.page);
      else status.textContent = "Aguardando o professor enviar a apresentação.";
    }
    if (data.type === "pdf_updated") await openPresentation(data.version, data.page);
    if (data.type === "page_changed") {
      page = data.page;
      await viewer.show(page);
    }
  };
  ws.onclose = () => {
    status.textContent = "Reconectando…";
    setTimeout(connect, 1500);
  };
}

connect();
window.addEventListener("resize", () => viewer.show(page));
