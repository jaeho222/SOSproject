"use client";
import { useId, useState } from "react";
import { Chevron } from "./FindingCard";

/** 접었다 펴는 패널. 결재에 바로 필요하지 않은 기록을 담는다. */
export default function Fold({ title, open: initial = false, children }: { title: string; open?: boolean; children: React.ReactNode }) {
  const [open, setOpen] = useState(initial);
  const id = useId();
  return (
    <section className="approval-panel">
      <div className="regen-top">
        <h2 className="panel-title">{title}</h2>
        <button type="button" className={`approval-more${open ? " is-open" : ""}`} style={{ margin: 0 }} aria-expanded={open} aria-controls={id} onClick={() => setOpen(!open)}>
          <span>{open ? "접기" : "펼치기"}<span className="sr-only">: {title}</span></span>
          <Chevron />
        </button>
      </div>
      <div id={id} className="approval-more-body" hidden={!open}>{children}</div>
    </section>
  );
}
