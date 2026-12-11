import Link from "next/link";

export const metadata = { title: "Privacy" };

/** Plain statement of what this deployment stores. Public: linked from the sign-in page. */
export default function Privacy() {
  const items: [string, string][] = [
    ["Your questions and answers", "Saved in this workspace's database so you can return to conversations. Admins can see questions asked in the workspace (Question history). They are deleted after the retention period an admin sets, or when you delete the conversation."],
    ["Files you upload", "Stored in the database and searchable only by the people you chose: everyone, a group, or only you."],
    ["Which AI model sees your question", "By default a model hosted on this same server. If an admin adds a Claude or ChatGPT key, questions and the passages used to answer them may be sent to that provider when the local model is unavailable."],
    ["Usage analytics", "Counts and timings only: when a question was asked, how long it took, whether it worked, which model answered, and thumbs up or down. Your identity is replaced by an anonymous code, and question and answer text is never included."],
    ["Error reports", "If error reporting is turned on, technical details of failures go to Sentry, with request contents, cookies and query strings removed."],
    ["Audit log", "Sign-ins and changes to people, access and settings are recorded with the time and IP address, for security."],
    ["Feedback", "Thumbs up or down and any comment you add to an answer are saved with that answer."],
  ];
  return (
    <div className="mx-auto max-w-2xl px-6 py-12">
      <h1 className="text-2xl font-semibold">Privacy</h1>
      <p className="mt-2 text-text2">What this workspace stores, and who can see it.</p>
      <dl className="mt-8 space-y-6">
        {items.map(([t, d]) => (
          <div key={t}>
            <dt className="font-medium">{t}</dt>
            <dd className="mt-1 text-text2">{d}</dd>
          </div>
        ))}
      </dl>
      <p className="mt-10 text-sm text-muted">Questions about your data go to your workspace admin. <Link href="/" className="text-accent hover:underline">Back to the app</Link></p>
    </div>
  );
}
