import Link from "next/link";
import { notFound } from "next/navigation";
import { ideas, truths } from "@/lib/copy/landing";
import { MONO_LABEL, pad2 } from "@/components/landing/section-heading";

export function generateStaticParams() {
  return truths.map((truth) => ({ id: String(truth.id) }));
}

export default async function PrinciplePage({ params }: { params: Promise<{ id: string }> }) {
  const { id } = await params;
  const truth = truths.find((t) => String(t.id) === id);
  if (!truth) notFound();
  const previous = truths.find((t) => t.id === truth.id - 1);
  const next = truths.find((t) => t.id === truth.id + 1);
  return (
    <main className="px-6 py-12">
      <div className="max-w-2xl mx-auto">
        <Link href="/" className="text-xs" style={{ color: "var(--accent-cyan)" }}>
          All principles
        </Link>
        <p className="mt-8" style={{ ...MONO_LABEL, color: "var(--accent-cyan)" }}>
          {pad2(truth.id)}
        </p>
        <h1 className="mt-2 text-3xl font-bold leading-tight" style={{ fontFamily: "var(--font-display)", color: "var(--text-primary)" }}>
          {truth.title}
        </h1>
        <p className="mt-2 text-sm font-medium" style={{ color: "var(--accent-amber)" }}>
          {truth.line}
        </p>
        <div className="mt-6 flex flex-col gap-4">
          {truth.essay.map((paragraph) => (
            <p key={paragraph} className="text-sm leading-relaxed" style={{ color: "var(--text-secondary)" }}>
              {paragraph}
            </p>
          ))}
        </div>
        <p className="mt-8 text-xs leading-relaxed" style={{ color: "var(--text-muted)" }}>
          <span className="block" style={MONO_LABEL}>
            {ideas.exampleLabel}
          </span>
          <span className="mt-1 block">{truth.example}</span>
        </p>
        <nav className="mt-10 flex justify-between border-t pt-4 text-xs" style={{ borderColor: "var(--border-subtle)" }}>
          {previous ? <Link href={`/principles/${previous.id}`}>{pad2(previous.id)} {previous.title}</Link> : <span />}
          {next ? <Link href={`/principles/${next.id}`}>{pad2(next.id)} {next.title}</Link> : <span />}
        </nav>
      </div>
    </main>
  );
}
