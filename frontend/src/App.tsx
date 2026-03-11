import React from "react";
import { VideoChat } from "./components/VideoChat";

const App: React.FC = () => {
  return (
    <div className="app-root">
      <header className="app-header">
        <h1>Conversational Vision Assistant</h1>
      </header>
      <main className="app-main">
        <VideoChat />
      </main>
    </div>
  );
};

export default App;

