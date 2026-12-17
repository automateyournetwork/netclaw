const { Marked } = require("marked") as typeof import("marked", {
  with: { "resolution-mode": "import" },
});
// Replies are untrusted: raw HTML, links and images are not parsed and stay text.
const off = () => undefined;
const marked = new Marked({
  breaks: true,
  tokenizer: {
    html: off,
    tag: off,
    def: off,
    link: off,
    reflink: off,
    autolink: off,
    url: off,
  },
  renderer: {
    // Below the panel's own h1 and h2.
    heading({ tokens }) {
      return `<h4>${this.parser.parseInline(tokens)}</h4>`;
    },
  },
});
/** Returns undefined when a reply cannot be formatted; Chat then shows it as is. */
export function markdown(value: string): string | undefined {
  try {
    return marked.parse(value) as string;
  } catch {
    return undefined;
  }
}
