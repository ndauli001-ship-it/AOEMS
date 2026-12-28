"use client";
import { useEffect } from "react";

// Gives every table cell its column name, so that on phones each row can be shown as a card with all its buttons.
export function StackTables() {
  useEffect(() => {
    const label = () => document.querySelectorAll("table").forEach(t => {
      const heads = Array.from(t.querySelectorAll("thead th"), h => h.textContent ?? "");
      t.querySelectorAll("tbody tr").forEach(r => Array.from(r.children).forEach((c, i) => c.setAttribute("data-label", heads[i] ?? "")));
    });
    label();
    const watch = new MutationObserver(label);
    watch.observe(document.body, { childList: true, subtree: true });
    return () => watch.disconnect();
  }, []);
  return null;
}
