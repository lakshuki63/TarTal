"use client";

import { useEffect, useRef, useState } from "react";
import { sendChat, tabQuery, type SongParams, type TabResponse } from "@/lib/api";
import { changes, historyOf, type ChatMessage } from "@/lib/chat";

const IDEAS = ["Make it easier", "I don't have a capo", "Plan a week of practice"];
const MAX_LENGTH = 500; // the backend refuses more

/** Ask for a change in words. The agent picks the settings; the page shows the tab it gets back. */
export function ChatBox({
  id,
  params,
  ready,
  onBusy,
  onChange,
}: {
  id: string;
  params: SongParams;
  ready: boolean; // a tab for `params` is on the page
  onBusy: (busy: boolean) => void;
  onChange: (params: SongParams, tab?: TabResponse) => void;
}) {
  const [messages, setMessages] = useState<ChatMessage[]>([]);
  const [text, setText] = useState("");
  const log = useRef<HTMLDivElement>(null);
  const waiting = messages.at(-1) !== undefined && messages.at(-1)?.reply === undefined;

  useEffect(() => {
    log.current?.scrollTo({ top: log.current.scrollHeight });
  }, [messages]);

  async function send(said: string) {
    if (!said || waiting || !ready) return;
    const mine: ChatMessage = { id: messages.length, said };
    const answer = (more: Partial<ChatMessage>) =>
      setMessages((all) => all.map((m) => (m.id === mine.id ? { ...m, ...more } : m)));
    setMessages([...messages, mine]);
    setText("");
    onBusy(true);
    try {
      const r = await sendChat(id, said, params, historyOf(messages));
      if (r.new_params && r.tab && r.alphatex !== null) {
        onChange(r.new_params, { tab: r.tab, alphatex: r.alphatex });
        answer({ reply: r.reply, change: { before: params, after: r.new_params } });
      } else {
        answer({ reply: r.reply });
      }
    } catch (e) {
      answer({ reply: e instanceof Error ? e.message : "Something went wrong.", failed: true });
      setText((now) => now || said);
    } finally {
      onBusy(false);
    }
  }

  return (
    <section aria-label="Ask for a change" className="order-3 space-y-3 rounded-lg bg-sheet p-5">
      <h2 className="font-semibold">Ask for a change</h2>
      {messages.length === 0 ? (
        <div className="flex flex-wrap gap-2">
          {IDEAS.map((idea) => (
            <button
              key={idea}
              type="button"
              className="btn text-sm"
              disabled={!ready}
              onClick={() => send(idea)}
            >
              {idea}
            </button>
          ))}
        </div>
      ) : (
        <div
          ref={log}
          role="log"
          aria-label="Conversation"
          tabIndex={0}
          className="max-h-80 space-y-3 overflow-y-auto text-sm"
        >
          {messages.map((m) => (
            <div key={m.id} className="space-y-2">
              <p className="ml-6 w-fit rounded-md bg-pine-soft px-3 py-2 wrap-anywhere whitespace-pre-line">
                {m.said}
              </p>
              {m.reply === undefined ? (
                <p className="text-muted">Thinking</p>
              ) : (
                <p className={`wrap-anywhere whitespace-pre-line ${m.failed ? "text-alert" : ""}`}>
                  {m.reply}
                </p>
              )}
              {m.change && (
                <div className="flex flex-wrap items-center gap-x-3 gap-y-1">
                  <span className="font-semibold text-pine">
                    {changes(m.change).join(". ") || "New tab"}
                  </span>
                  {tabQuery(m.change.after) === tabQuery(params) && !waiting && (
                    <button
                      type="button"
                      className="link min-h-11 cursor-pointer"
                      onClick={() => m.change && onChange(m.change.before)}
                    >
                      Undo
                    </button>
                  )}
                </div>
              )}
            </div>
          ))}
        </div>
      )}
      <form
        className="flex gap-2"
        onSubmit={(e) => {
          e.preventDefault();
          send(text.trim());
        }}
      >
        <input
          className="field min-w-0"
          aria-label="Your message"
          placeholder="Make part 2 easier"
          maxLength={MAX_LENGTH}
          value={text}
          onChange={(e) => setText(e.target.value)}
        />
        <button type="submit" className="btn" disabled={!ready || waiting || !text.trim()}>
          Send
        </button>
      </form>
    </section>
  );
}
