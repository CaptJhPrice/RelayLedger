import { useRef, useState } from "react";
import { errorMessage } from "../../api/client";
import { ErrorState } from "../../design/ui";

export function useAction() {
  const locked = useRef(false);
  const [pending, setPending] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [message, setMessage] = useState("");
  async function run(action: () => Promise<void>, success: string) {
    if (locked.current) return;
    locked.current = true;
    setPending(true);
    setError(null);
    setMessage("");
    try {
      await action();
      setMessage(success);
    } catch (error) {
      setError(errorMessage(error));
    } finally {
      locked.current = false;
      setPending(false);
    }
  }
  return { pending, error, message, run };
}
export function ActionFeedback({
  action,
}: {
  action: ReturnType<typeof useAction>;
}) {
  return (
    <>
      {action.error && <ErrorState message={action.error} />}
      {action.message && (
        <div role="status" className="success-message">
          {action.message}
        </div>
      )}
    </>
  );
}
export function Denied() {
  return (
    <div className="panel">
      <h2>Access denied</h2>
      <p className="small-text">
        This workspace requires an administrator role for this action.
      </p>
    </div>
  );
}
