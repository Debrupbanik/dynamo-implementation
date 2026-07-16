"use client";

import { useState, useEffect } from "react";
import styles from "./OperationsConsole.module.css";

interface OperationsConsoleProps {
  onGet: (key: string) => void;
  onPut: (key: string, value: string) => void;
  lastResult: Record<string, unknown> | null;
  allKeys: string[];
  isPutTarget?: boolean;
  isGetTarget?: boolean;
}

export default function OperationsConsole({
  onGet,
  onPut,
  lastResult,
  allKeys,
  isPutTarget = false,
  isGetTarget = false,
}: OperationsConsoleProps) {
  const [key, setKey] = useState("");
  const [value, setValue] = useState("");

  // Prefill values for guided game quests
  useEffect(() => {
    if (isPutTarget && !key) {
      setKey("cart_1");
      setValue(JSON.stringify({ items: ["laptop"] }));
    }
  }, [isPutTarget, key]);

  return (
    <div className={styles.container}>
      <div className="section-header">
        <h2 className="section-title">
          <span>Operations Console</span>
        </h2>
      </div>

      <div className={styles.form}>
        <label className={styles.label}>Key</label>
        <input
          className="input"
          value={key}
          onChange={(e) => setKey(e.target.value)}
          placeholder="shopping_cart_42"
          id="key-input"
        />

        <label className={styles.label}>Value</label>
        <textarea
          className={`input ${styles.textarea}`}
          value={value}
          onChange={(e) => setValue(e.target.value)}
          placeholder='{"item": "laptop", "qty": 1}'
          rows={3}
          id="value-input"
        />

        <div className={styles.buttons}>
          <button
            className={`btn btn-primary ${isGetTarget ? "game-target" : ""}`}
            onClick={() => key && onGet(key)}
            disabled={!key}
            id="get-button"
          >
            📖 GET
          </button>
          <button
            className={`btn btn-success ${isPutTarget ? "game-target" : ""}`}
            onClick={() => {
              if (key && value) onPut(key, value);
            }}
            disabled={!key || !value}
            id="put-button"
          >
            ✏️ PUT
          </button>
        </div>
      </div>

      {lastResult && (
        <div className={styles.result}>
          <label className={styles.label}>Response</label>
          <div className="code-block">
            {JSON.stringify(lastResult, null, 2)}
          </div>
        </div>
      )}

      {allKeys.length > 0 && (
        <div className={styles.keysList}>
          <label className={styles.label}>
            Stored Keys ({allKeys.length})
          </label>
          <div className={styles.keysScroll}>
            {allKeys.map((k) => (
              <button
                key={k}
                className={styles.keyChip}
                onClick={() => {
                  setKey(k);
                  onGet(k);
                }}
              >
                {k}
              </button>
            ))}
          </div>
        </div>
      )}
    </div>
  );
}
