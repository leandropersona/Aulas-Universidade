// Small PDF.js wrapper shared by the teacher and student pages.
// PDF.js is deliberately served from this application, never from a CDN.
import * as pdfjsLib from "/static/vendor/pdfjs/build/pdf.mjs";
pdfjsLib.GlobalWorkerOptions.workerSrc = "/static/vendor/pdfjs/build/pdf.worker.mjs";

export class PdfViewer {
  constructor(container, onLoaded) {
    this.container = container; this.onLoaded = onLoaded; this.document = null; this.page = 1;
    this.loadId = 0; this.renderId = 0; this.renderTask = null;
  }
  async load(version) {
    const loadId = ++this.loadId;
    ++this.renderId;
    this.renderTask?.cancel();
    this.renderTask = null;
    this.container.innerHTML = "<p>Carregando apresentação…</p>";
    const document = await pdfjsLib.getDocument(`/pdf/current?v=${version}`).promise;
    if (loadId !== this.loadId) {
      document.destroy();
      return;
    }
    this.document = document;
    this.onLoaded?.(this.document.numPages);
  }
  async show(page) {
    if (!this.document) return;
    const renderId = ++this.renderId;
    this.renderTask?.cancel();
    this.page = Math.max(1, Math.min(page, this.document.numPages));
    const pdfPage = await this.document.getPage(this.page);
    if (renderId !== this.renderId) return;
    const base = pdfPage.getViewport({ scale: 1 });
    const width = Math.max(260, this.container.clientWidth - 32);
    const height = Math.max(260, this.container.clientHeight - 32);
    const viewport = pdfPage.getViewport({ scale: Math.min(width / base.width, height / base.height) });
    const canvas = document.createElement("canvas");
    canvas.className = "pdf-page";
    canvas.width = Math.floor(viewport.width); canvas.height = Math.floor(viewport.height);
    const task = pdfPage.render({ canvasContext: canvas.getContext("2d"), viewport });
    this.renderTask = task;
    try { await task.promise; } catch (error) { if (renderId !== this.renderId) return; throw error; }
    if (renderId !== this.renderId) return;
    this.renderTask = null;
    this.container.replaceChildren(canvas);
  }
}
