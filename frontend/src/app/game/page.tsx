"use client";
import Link from "next/link";
import { useMemo, useState } from "react";
import { SCENARIOS, TYPE_LABEL, type Scenario } from "@/lib/game-data";

function shuffle<T>(a: T[]): T[] {
  const b = [...a];
  for (let i = b.length - 1; i > 0; i--) {
    const j = Math.floor(Math.random() * (i + 1));
    [b[i], b[j]] = [b[j], b[i]];
  }
  return b;
}

const ICON: Record<Scenario["type"], string> = { sms: "💬", call: "📞", link: "🔗", social: "👥", transfer: "💸" };

export default function GamePage() {
  const [stage, setStage] = useState<"intro" | "play" | "done">("intro");
  const [order, setOrder] = useState<Scenario[]>(SCENARIOS);
  const [idx, setIdx] = useState(0);
  const [picked, setPicked] = useState<number | null>(null);
  const [score, setScore] = useState(0);
  const [streak, setStreak] = useState(0);
  const [best, setBest] = useState(0);

  const sc = order[idx];
  const correct = picked !== null && sc.options[picked].correct;

  function start() {
    setOrder(shuffle(SCENARIOS));
    setIdx(0);
    setPicked(null);
    setScore(0);
    setStreak(0);
    setBest(0);
    setStage("play");
  }
  function choose(i: number) {
    if (picked !== null) return;
    setPicked(i);
    if (sc.options[i].correct) {
      setScore((s) => s + 10 + streak * 2);
      setStreak((s) => {
        setBest((b) => Math.max(b, s + 1));
        return s + 1;
      });
    } else setStreak(0);
  }
  function next() {
    if (idx + 1 >= order.length) setStage("done");
    else {
      setIdx(idx + 1);
      setPicked(null);
    }
  }

  const maxScore = useMemo(() => SCENARIOS.reduce((acc, _, i) => acc + 10 + i * 2, 0), []);
  const rank =
    score >= maxScore * 0.75
      ? { t: "Chuyên gia an toàn số 🏆", d: "Bạn nhận diện lừa đảo rất tốt. Hãy chia sẻ kiến thức cho người thân nhé!" }
      : score >= maxScore * 0.4
        ? { t: "Người dùng cảnh giác 🛡️", d: "Khá tốt! Ôn lại các tình huống bạn trả lời sai để không mắc bẫy." }
        : { t: "Cần nâng cao cảnh giác ⚠️", d: "Kẻ gian rất tinh vi. Hãy dùng AI Scam Checker và Trust Check khi nghi ngờ." };

  if (stage === "intro")
    return (
      <div className="card mx-auto max-w-2xl p-8 text-center sm:p-12">
        <div className="mx-auto mb-4 grid h-20 w-20 place-items-center rounded-3xl bg-gradient-to-br from-brand-500 to-emerald-500 text-4xl">🎮</div>
        <span className="rounded-full bg-brand-100 px-3 py-1 text-xs font-bold uppercase text-brand-700">Chức năng 4</span>
        <h1 className="mt-3 text-3xl font-extrabold text-navy">Anti-Scam Game</h1>
        <p className="mx-auto mt-3 max-w-lg text-slate-600">
          {SCENARIOS.length} tình huống mô phỏng lừa đảo có thật: tin nhắn, cuộc gọi, đường link, mạng xã hội. Trả lời đúng liên tiếp để nhận
          thưởng chuỗi (combo). Bạn có thoát được bẫy của kẻ gian?
        </p>
        <button className="btn-primary mt-8 px-8" onClick={start}>
          Bắt đầu chơi
        </button>
      </div>
    );

  if (stage === "done")
    return (
      <div className="card mx-auto max-w-2xl p-8 text-center sm:p-12">
        <p className="text-sm text-slate-500">Điểm của bạn</p>
        <p className="text-6xl font-extrabold text-brand-600">{score}</p>
        <p className="mt-1 text-sm text-slate-500">Chuỗi đúng dài nhất: {best}</p>
        <h2 className="mt-6 text-2xl font-bold text-navy">{rank.t}</h2>
        <p className="mt-2 text-slate-600">{rank.d}</p>
        <div className="mt-8 flex flex-wrap justify-center gap-3">
          <button className="btn-primary" onClick={start}>
            Chơi lại
          </button>
          <Link href="/scam-checker" className="btn-ghost">
            Thử AI Scam Checker
          </Link>
        </div>
      </div>
    );

  return (
    <div className="mx-auto max-w-2xl">
      <div className="mb-4 flex items-center justify-between text-sm">
        <span className="font-semibold text-slate-600">
          Tình huống {idx + 1}/{order.length}
        </span>
        <span className="flex gap-3">
          <span className="rounded-full bg-amber-100 px-3 py-1 font-bold text-amber-800">🔥 Combo {streak}</span>
          <span className="rounded-full bg-brand-100 px-3 py-1 font-bold text-brand-700">⭐ {score} điểm</span>
        </span>
      </div>
      <div className="mb-6 h-2 rounded-full bg-slate-200">
        <div className="h-2 rounded-full bg-brand-500 transition-all" style={{ width: `${((idx + (picked !== null ? 1 : 0)) / order.length) * 100}%` }} />
      </div>

      <div className="card p-6 sm:p-8">
        <div className="mb-4 flex items-center gap-3">
          <span className="grid h-11 w-11 place-items-center rounded-xl bg-slate-100 text-2xl">{ICON[sc.type]}</span>
          <div>
            <p className="text-xs font-bold uppercase text-brand-600">{TYPE_LABEL[sc.type]}</p>
            <p className="text-sm text-slate-500">Từ: {sc.from}</p>
          </div>
        </div>
        <div className="rounded-2xl bg-slate-50 p-5 text-slate-800 shadow-inner">
          <p className={sc.type === "link" ? "break-all font-mono text-sm" : "leading-relaxed"}>{sc.content}</p>
        </div>
        <h2 className="mt-6 text-lg font-bold text-navy">{sc.question}</h2>
        <div className="mt-4 space-y-3">
          {sc.options.map((o, i) => {
            const state =
              picked === null ? "border-slate-200 hover:border-brand-500 hover:bg-brand-50"
              : o.correct ? "border-emerald-500 bg-emerald-50"
              : picked === i ? "border-red-500 bg-red-50" : "border-slate-200 opacity-60";
            return (
              <button key={i} onClick={() => choose(i)} disabled={picked !== null}
                className={`flex w-full items-center gap-3 rounded-xl border-2 p-4 text-left font-medium transition ${state}`}>
                <span className="grid h-7 w-7 shrink-0 place-items-center rounded-full bg-white text-sm font-bold shadow">{String.fromCharCode(65 + i)}</span>
                {o.text}
                {picked !== null && o.correct && <span className="ml-auto text-emerald-600">✓</span>}
              </button>
            );
          })}
        </div>
        {picked !== null && (
          <div className={`mt-6 rounded-2xl p-5 ${correct ? "bg-emerald-50 text-emerald-900" : "bg-red-50 text-red-900"}`}>
            <p className="font-bold">{correct ? "Chính xác! 🎉" : "Bạn đã mắc bẫy! 😱"}</p>
            <p className="mt-1 text-sm">{sc.explain}</p>
            <button className="btn-primary mt-4" onClick={next}>
              {idx + 1 >= order.length ? "Xem kết quả" : "Tình huống tiếp theo →"}
            </button>
          </div>
        )}
      </div>
    </div>
  );
}
