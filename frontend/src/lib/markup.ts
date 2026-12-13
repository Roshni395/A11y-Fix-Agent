/** The element's opening HTML as it would be with the attributes applied. Template content
 * is inert, so nothing in the page's markup runs or loads. Null when it cannot be parsed
 * alone, as for <html>. */
export function withAttributes(html: string, attributes: Record<string, string>): string | null {
  const template = document.createElement("template");
  template.innerHTML = html;
  const element = template.content.firstElementChild;
  const tag = /^\s*<([a-z][\w-]*)/i.exec(html)?.[1];
  if (!element || element.tagName.toLowerCase() !== tag?.toLowerCase()) return null;
  for (const [name, value] of Object.entries(attributes)) element.setAttribute(name, value);
  return element.outerHTML;
}
