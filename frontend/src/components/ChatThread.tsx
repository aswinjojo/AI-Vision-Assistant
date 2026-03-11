import React, { useEffect, useRef } from "react";
import { ChatMessage } from "../types";

interface Props {
  messages: ChatMessage[];
  interimTranscript: string;
  isWaitingForAssistant: boolean;
}

export const ChatThread: React.FC<Props> = ({
  messages,
  interimTranscript,
  isWaitingForAssistant,
}) => {
  const chatEndRef = useRef<HTMLDivElement | null>(null);

  useEffect(() => {
    chatEndRef.current?.scrollIntoView({ behavior: "smooth" });
  }, [messages, interimTranscript, isWaitingForAssistant]);

  return (
    <div className="chat-container">
      <h2>Conversation</h2>
      <div className="chat-messages">
        {messages.length === 0 && !interimTranscript && (
          <div className="chat-empty">No messages yet. Start talking...</div>
        )}

        {messages.map((msg) => (
          <div key={msg.id} className={`chat-message chat-${msg.role}`}>
            <div className="chat-role">{msg.role === "user" ? "You" : "Assistant"}</div>
            <div className="chat-bubble">{msg.content}</div>
          </div>
        ))}

        {interimTranscript && (
          <div className="chat-message chat-user chat-interim">
            <div className="chat-role">You</div>
            <div className="chat-bubble chat-bubble-interim">{interimTranscript}</div>
          </div>
        )}

        {isWaitingForAssistant && (
          <div className="chat-message chat-assistant">
            <div className="chat-role">Assistant</div>
            <div className="chat-bubble chat-bubble-thinking">
              <span className="thinking-dot" />
              <span className="thinking-dot" />
              <span className="thinking-dot" />
            </div>
          </div>
        )}

        <div ref={chatEndRef} />
      </div>
    </div>
  );
};
