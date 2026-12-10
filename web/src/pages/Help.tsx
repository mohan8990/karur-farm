import * as React from "react";
import { useQuery } from "@tanstack/react-query";
import ReactMarkdown from "react-markdown";
import remarkGfm from "remark-gfm";
import { api } from "@/lib/api";
import { GLOSSARY } from "@/lib/glossary";
import { Input } from "@/components/ui/input";
import { PageHeader, Q, Section } from "@/components/common";
import { cn } from "@/lib/utils";

function Doc({ name }: { name: string }) {
  const q = useQuery({ queryKey: ["doc", name], queryFn: () => api.text(`/api/docs/${name}`), staleTime: Infinity });
  return (
    <Q q={q} what="Loading document">
      {(md: string) => (
        <article className="prose prose-sm max-w-none dark:prose-invert prose-headings:scroll-mt-16 prose-a:text-primary prose-code:before:content-none prose-code:after:content-none">
          <ReactMarkdown
            remarkPlugins={[remarkGfm]}
            components={{
              a: ({ href, children }) => {
                const m = href?.match(/^(?:\.\.\/)?(?:docs\/)?([a-z_]+)\.md$/i);
                if (m) return <a href={`/help?doc=${m[1] === "README" ? "README" : m[1]}`}>{children}</a>;
                return <a href={href} target={href?.startsWith("#") ? undefined : "_blank"} rel="noreferrer">{children}</a>;
              },
            }}
          >
            {md}
          </ReactMarkdown>
        </article>
      )}
    </Q>
  );
}

export default function HelpPage() {
  const docs = useQuery({ queryKey: ["docs"], queryFn: () => api.get("/api/docs") });
  const params = new URLSearchParams(window.location.search);
  const [sel, setSel] = React.useState<string>(params.get("doc") || "glossary");
  const [filter, setFilter] = React.useState("");
  return (
    <div className="space-y-5">
      <PageHeader
        title="Help"
        purpose="The documentation, rendered from the repository (README, docs/architecture.md, docs/accuracy.md), and a glossary of every term the app uses, in plain English. Start with the glossary, then accuracy.md for what 'accurate' can and cannot mean here."
      />
      <div className="flex flex-wrap gap-2">
        {[{ name: "glossary", title: "Glossary" }, ...(docs.data?.docs ?? [])].map((d: any) => (
          <button key={d.name} onClick={() => setSel(d.name)} className={cn("rounded-md border px-3 py-1.5 text-sm", sel === d.name ? "border-primary bg-secondary font-medium" : "text-muted-foreground hover:bg-accent")}>
            {d.title}
          </button>
        ))}
      </div>
      {sel === "glossary" ? (
        <Section title="Glossary">
          <Input className="mb-4 max-w-xs" placeholder="Filter terms..." value={filter} onChange={(e) => setFilter(e.target.value)} />
          <dl className="grid gap-x-8 gap-y-4 md:grid-cols-2">
            {GLOSSARY.filter((g) => !filter || (g.term + g.text).toLowerCase().includes(filter.toLowerCase())).map((g) => (
              <div key={g.term}>
                <dt className="font-semibold">{g.term}</dt>
                <dd className="mt-0.5 text-sm leading-relaxed text-muted-foreground">{g.text}</dd>
              </div>
            ))}
          </dl>
        </Section>
      ) : (
        <Section title={docs.data?.docs.find((d: any) => d.name === sel)?.path ?? sel}>
          <Doc name={sel} />
        </Section>
      )}
    </div>
  );
}
