import { PdfViewer } from "/static/js/pdf_viewer.js";
const input = document.querySelector("#pdf-input"), status = document.querySelector("#upload-status");
const previous = document.querySelector("#previous"), next = document.querySelector("#next"), label = document.querySelector("#page-label");
const openProjector = document.querySelector("#open-projector");
const networkStatus = document.querySelector("#network-status");
const networkAddress = document.querySelector("#network-address");
let page = 1, pages = 0, version = 0;
let availableNetworks = [];
const csrfToken = document.querySelector('meta[name="csrf-token"]').content;
const viewer = new PdfViewer(document.querySelector("#pdf-viewer"), total => { pages = total; refresh(); });

function refresh() { label.textContent = `Página ${page} / ${pages || "—"}`; previous.disabled = page <= 1 || !pages; next.disabled = page >= pages || !pages; }
async function setPage(target) { if (!pages) return; page = Math.max(1, Math.min(target, pages)); await viewer.show(page); refresh(); await fetch("/api/page", {method:"POST",headers:{"Content-Type":"application/json","X-CSRF-Token":csrfToken},body:JSON.stringify({page})}); }
previous.onclick = () => setPage(page - 1); next.onclick = () => setPage(page + 1);
openProjector.onclick = () => {
  const projector = window.open("/projetor", "classsync-projector", "popup=yes,width=1280,height=800");
  if (projector) {
    window.focus();
  }
};

document.addEventListener("keydown", event => {
  if (event.ctrlKey || event.metaKey || event.altKey || event.target.closest("input, textarea, select, button, a")) return;
  const forward = ["ArrowRight", "PageDown", " "].includes(event.key);
  const backward = ["ArrowLeft", "PageUp"].includes(event.key);
  if (!forward && !backward) return;
  event.preventDefault();
  setPage(page + (forward ? 1 : -1));
});
input.onchange = async () => { const file = input.files[0]; if (!file) return; status.textContent = "Enviando PDF…"; const form = new FormData(); form.append("file", file); try { const r = await fetch("/api/pdf", {method:"POST",headers:{"X-CSRF-Token":csrfToken},body:form}); if (!r.ok) throw new Error((await r.json()).detail); const data = await r.json(); version = data.version; page = 1; await viewer.load(version); await viewer.show(page); status.textContent = `${file.name} carregado.`; } catch (e) { status.textContent = `Erro: ${e.message}`; } refresh(); };
async function updateNetworkStatus() {
  try {
    const network = await (await fetch("/api/network", {cache: "no-store"})).json();
    if (network.network_available) {
      networkStatus.textContent = `Rede local disponível em ${network.address}.`;
      networkStatus.dataset.state = "available";
    } else {
      networkStatus.textContent = "Nenhuma rede local detectada. Ative o hotspot e verifique novamente.";
      networkStatus.dataset.state = "unavailable";
    }
    return network;
  } catch {
    networkStatus.textContent = "Não foi possível verificar a rede local.";
    networkStatus.dataset.state = "unavailable";
    return null;
  }
}
function showStudentAddress(join) { document.querySelector("#student-url").href = join; document.querySelector("#student-url").textContent = join; document.querySelector("#qr-code").src = `/api/qrcode?url=${encodeURIComponent(join)}`; }
function updateNetworkPicker(network) {
  availableNetworks = network.networks || [];
  const previousAddress = networkAddress.value;
  networkAddress.replaceChildren();
  for (const option of availableNetworks) {
    const element = document.createElement("option");
    element.value = option.address;
    element.textContent = option.label;
    networkAddress.append(element);
  }
  networkAddress.disabled = !availableNetworks.length;
  networkAddress.value = availableNetworks.some(option => option.address === previousAddress) ? previousAddress : network.address;
}
function selectedNetwork() { return availableNetworks.find(option => option.address === networkAddress.value); }
async function setupQr() { let join = `${location.origin}/aluno`; const network = await updateNetworkStatus(); if (network?.network_available) { updateNetworkPicker(network); join = selectedNetwork()?.lan_url || network.lan_url; } showStudentAddress(join); }
networkAddress.onchange = () => { const network = selectedNetwork(); if (network) showStudentAddress(network.lan_url); };
function socket() { const ws = new WebSocket(`${location.protocol === "https:" ? "wss" : "ws"}://${location.host}/ws/teacher`); ws.onmessage = async e => { const data = JSON.parse(e.data); if (data.type === "state" && data.has_pdf) { version = data.version; page = data.page; await viewer.load(version); await viewer.show(page); refresh(); } if (data.type === "audience") document.querySelector("#audience").textContent = `${data.students} aluno${data.students === 1 ? "" : "s"} conectado${data.students === 1 ? "" : "s"}`; }; ws.onclose = () => setTimeout(socket, 1500); }
setupQr(); socket(); window.addEventListener("resize", () => viewer.show(page));
window.setInterval(setupQr, 15000);
