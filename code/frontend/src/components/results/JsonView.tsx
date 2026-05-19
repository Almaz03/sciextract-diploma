import type { ExtractionResult } from "../../api/types";

interface JsonViewProps {
  data: ExtractionResult;
}

function highlightJson(raw: string): string {
  return raw
    .replace(/&/g, "&amp;")
    .replace(/</g, "&lt;")
    .replace(/("(?:[^"\\]|\\.)*")(\s*:)/g, '<span class="jk">$1</span>$2')
    .replace(/:\s*("(?:[^"\\]|\\.)*")/g, ': <span class="js">$1</span>')
    .replace(/:\s*(-?\d+\.?\d*)/g, ': <span class="jn">$1</span>')
    .replace(/([{}[\],])/g, '<span class="jp">$1</span>');
}

export function JsonView({ data }: JsonViewProps) {
  const html = highlightJson(JSON.stringify(data, null, 2));
  return <pre className="json-view" dangerouslySetInnerHTML={{ __html: html }} />;
}
