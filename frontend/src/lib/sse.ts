/** SSE text ko messages mein todta hai. Network chunk kahin se bhi toot sakta hai (line ke beech, "\r\n" ke beech), parser sambhalta hai. */
export interface SseMessage {
  event: string;
  data: string;
  id: string | null;
}

export class SseParser {
  private buf = "";
  private event = "";
  private data: string[] = [];
  private id: string | null = null;
  /** Server ka `retry:` (ms), agar aaya. */
  retryMs: number | null = null;

  /** Naya text do; jitne poore messages mile wo wapas. */
  push(chunk: string): SseMessage[] {
    this.buf += chunk;
    const out: SseMessage[] = [];
    // Line ka end: \r\n, \n ya \r. Akela \r aakhir mein ho to ho sakta hai \n agle chunk mein aaye: use rok kar rakho.
    for (;;) {
      const m = /\r\n|\n|\r(?!$)/.exec(this.buf);
      if (m === null) break;
      const line = this.buf.slice(0, m.index);
      this.buf = this.buf.slice(m.index + m[0].length);
      const msg = this.line(line);
      if (msg) out.push(msg);
    }
    return out;
  }

  private line(line: string): SseMessage | null {
    if (line === "") {
      if (this.data.length === 0) {
        this.event = "";
        return null;
      }
      const msg: SseMessage = { event: this.event || "message", data: this.data.join("\n"), id: this.id };
      this.event = "";
      this.data = [];
      return msg;
    }
    if (line.startsWith(":")) return null; // comment (heartbeat)
    const i = line.indexOf(":");
    const field = i === -1 ? line : line.slice(0, i);
    let value = i === -1 ? "" : line.slice(i + 1);
    if (value.startsWith(" ")) value = value.slice(1);
    if (field === "event") this.event = value;
    else if (field === "data") this.data.push(value);
    else if (field === "id") {
      if (!value.includes("\0")) this.id = value;
    } else if (field === "retry" && /^\d+$/.test(value)) this.retryMs = Number(value);
    return null;
  }
}
