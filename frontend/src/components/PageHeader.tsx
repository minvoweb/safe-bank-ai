export default function PageHeader({ tag, title, desc }: { tag: string; title: string; desc: string }) {
  return (
    <div className="mb-8">
      <span className="rounded-full bg-brand-100 px-3 py-1 text-xs font-bold uppercase tracking-wide text-brand-700">{tag}</span>
      <h1 className="mt-3 text-3xl font-extrabold tracking-tight text-navy sm:text-4xl">{title}</h1>
      <p className="mt-2 max-w-3xl text-slate-600">{desc}</p>
    </div>
  );
}

export function ErrorBox({ msg }: { msg: string }) {
  return <div className="rounded-xl border border-red-200 bg-red-50 p-4 text-sm text-red-700">{msg}</div>;
}

export function EmptyResult({ text }: { text: string }) {
  return (
    <div className="card grid min-h-[320px] place-items-center p-8 text-center text-slate-500">
      <div>
        <div className="mx-auto mb-4 grid h-16 w-16 place-items-center rounded-2xl bg-brand-50 text-3xl">🛡️</div>
        <p>{text}</p>
      </div>
    </div>
  );
}

export function Spinner() {
  return <span className="h-4 w-4 animate-spin rounded-full border-2 border-white/40 border-t-white" />;
}
