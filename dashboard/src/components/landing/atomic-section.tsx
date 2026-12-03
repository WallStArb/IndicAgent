import Link from "next/link";
import { atomicCopy } from "@/lib/copy/landing";
import { MONO_LABEL, SectionHeading } from "./section-heading";

/** The kinds of atomic feature, briefly, with a link to the longer explanation. */
export function AtomicSection() {
  return (
    <section className="px-6 py-12 border-t" style={{ borderColor: "var(--border-subtle)" }}>
      <div className="max-w-7xl mx-auto">
        <SectionHeading eyebrow={atomicCopy.eyebrow} title={atomicCopy.title} intro={atomicCopy.intro} />
        <div className="grid gap-px sm:grid-cols-2 lg:grid-cols-4" style={{ background: "var(--border-subtle)" }}>
          {atomicCopy.groups.map((group) => (
            <div key={group.name} className="p-5" style={{ background: "#080b11" }}>
              <p className="text-sm font-semibold" style={{ color: "var(--text-primary)" }}>
                {group.name}
              </p>
              <p className="mt-1 text-xs leading-relaxed" style={{ color: "var(--text-secondary)" }}>
                {group.line}
              </p>
            </div>
          ))}
        </div>
        <Link href="/features" className="mt-6 inline-block text-xs" style={{ ...MONO_LABEL, color: "var(--accent-cyan)" }}>
          {atomicCopy.link}
        </Link>
      </div>
    </section>
  );
}
