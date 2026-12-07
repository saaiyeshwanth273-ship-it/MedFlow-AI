import { useEffect, useState, type FormEvent } from "react";
import { useNavigate } from "react-router-dom";
import { useAuth } from "../context/AuthContext";
import { useLiveAnnouncer } from "../context/LiveAnnouncerContext";
import { getErrorMessage } from "../utils/errors";

export function useLoginForm() {
  const { user, sessionMessage, clearSessionMessage, login } = useAuth();
  const { announce } = useLiveAnnouncer();
  const navigate = useNavigate();

  const [username, setUsername] = useState("");
  const [password, setPassword] = useState("");
  const [submitting, setSubmitting] = useState(false);
  const [errorMsg, setErrorMsg] = useState<string | null>(null);

  useEffect(() => {
    if (sessionMessage) {
      announce(sessionMessage);
    }
  }, [sessionMessage, announce]);

  const handleSubmit = async (event: FormEvent) => {
    event.preventDefault();
    if (!username.trim() || !password) {
      setErrorMsg("Enter both username and password to sign in.");
      return;
    }
    setSubmitting(true);
    setErrorMsg(null);
    clearSessionMessage();
    try {
      await login(username.trim(), password);
      navigate("/", { replace: true });
    } catch (err) {
      setErrorMsg(getErrorMessage(err, "Unable to sign in. Check credentials and retry."));
    } finally {
      setSubmitting(false);
    }
  };

  return {
    user,
    sessionMessage,
    username,
    password,
    submitting,
    errorMsg,
    setUsername,
    setPassword,
    handleSubmit,
  };
}
