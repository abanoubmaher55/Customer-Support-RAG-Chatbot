export type ChatRole = "user" | "assistant";

export type ChatMessage = {
  id: string;
  role: ChatRole;
  content: string;
};

export function MessageBubble({ message }: { message: ChatMessage }) {
  const isUser = message.role === "user";

  return (
    <div className={isUser ? "flex justify-end" : "flex justify-start"}>
      <div
        className={
          isUser
            ? "max-w-[80%] rounded-[22px] bg-user px-4 py-2.5 text-[15px] leading-6 text-ink"
            : "max-w-[85%] px-1 py-1 text-[15px] leading-7 text-ink"
        }
      >
        {message.content}
      </div>
    </div>
  );
}
