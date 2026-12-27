import { useEffect, useId, useState, type FormEvent } from "react";

import { ApiError } from "../api/client";
import { useAuth } from "../auth/AuthContext";
import { LogoMark } from "../components/Logo";
import { Roster } from "../components/Roster";
import { ThemeToggle } from "../components/ThemeToggle";
import { clearFlash, peekFlash, setFlash } from "../lib/flash";
import { Link, navigate } from "../lib/router";
import { RATE_LIMITED_MESSAGE } from "../lib/errors";

type Mode = "login" | "register";
type Field = "name" | "email" | "password";
type FieldErrors = Partial<Record<Field, string>>;

const EMAIL = /[^@\s]+@[^@\s]+\.[^@\s]+/;
const MESSAGES: Record<Field, string> = {
  name: "Enter your name (up to 100 characters).",
  email: "Enter a valid email address.",
  password: "Use 8 to 128 characters.",
};

function validate(mode: Mode, name: string, email: string, password: string): FieldErrors {
  const errors: FieldErrors = {};
  const cleanEmail = email.trim();
  if (!EMAIL.test(cleanEmail) || cleanEmail.length > 254) errors.email = MESSAGES.email;
  if (mode === "register") {
    if (name.trim().length === 0 || name.trim().length > 100) errors.name = MESSAGES.name;
    if (password.length < 8 || password.length > 128) errors.password = MESSAGES.password;
  } else if (password.length === 0) {
    errors.password = "Enter your password.";
  }
  return errors;
}

/** Server ke error codes ko user ke liye saaf English mein badalta hai (server ka message dikhate nahi). */
function describe(err: unknown, mode: Mode): { form?: string; fields?: FieldErrors } {
  if (!(err instanceof ApiError)) return { form: "Something went wrong. Try again." };
  switch (err.code) {
    case "INVALID_CREDENTIALS":
      return { form: "The email or password is incorrect." };
    case "EMAIL_TAKEN":
      return { fields: { email: "An account with this email already exists." } };
    case "RATE_LIMITED":
      return { form: RATE_LIMITED_MESSAGE };
    case "NETWORK_ERROR":
      return { form: "Cannot reach the server. Check that the backend is running, then try again." };
    case "VALIDATION_ERROR": {
      const fields: FieldErrors = {};
      for (const d of err.details ?? []) {
        const key = d.field.split(".").pop() as Field;
        if (key in MESSAGES) fields[key] = MESSAGES[key];
      }
      return Object.keys(fields).length > 0 ? { fields } : { form: "Check the details and try again." };
    }
    default:
      return { form: mode === "login" ? "Could not sign you in. Try again." : "Could not create your account. Try again." };
  }
}

const REDIRECT_MS = 2400;

/** Account ban jane ke baad ka animated tasdeeqi view; thori der baad sign in page khud khul jata hai. */
function AccountCreated({ email, onContinue }: { email: string; onContinue: () => void }) {
  useEffect(() => {
    const t = window.setTimeout(onContinue, REDIRECT_MS);
    return () => window.clearTimeout(t);
  }, [onContinue]);

  return (
    <div className="created" role="status">
      <svg className="created-mark" viewBox="0 0 52 52" width="72" height="72" aria-hidden="true">
        <circle className="created-ring" cx="26" cy="26" r="23" fill="none" strokeWidth="3" />
        <path className="created-tick" d="M15 27.5l7.5 7.5L37.5 19" fill="none" strokeWidth="3.5" strokeLinecap="round" strokeLinejoin="round" />
      </svg>
      <h2 className="auth-title">Account created</h2>
      <p className="created-text">
        Welcome aboard. Taking you to sign in as <strong>{email}</strong>…
      </p>
      <button type="button" className="button button-primary button-block" onClick={onContinue}>
        Go to sign in
      </button>
    </div>
  );
}

export function AuthPage({ mode }: { mode: Mode }) {
  const { login, register } = useAuth();
  const ids = { name: useId(), email: useId(), password: useId() };
  const [name, setName] = useState("");
  const [flash] = useState(peekFlash);
  const [email, setEmail] = useState(mode === "login" ? (flash?.email ?? "") : "");
  const [createdFor, setCreatedFor] = useState<string | null>(null);
  const [password, setPassword] = useState("");
  const [fieldErrors, setFieldErrors] = useState<FieldErrors>({});
  const [formError, setFormError] = useState<string | null>(null);
  const [pending, setPending] = useState(false);

  const isLogin = mode === "login";

  // Flash ek hi baar dikhana hai: dikhane ke baad saaf.
  useEffect(() => {
    clearFlash();
  }, []);

  function goToSignIn() {
    if (createdFor === null) return;
    setFlash({ kind: "account-created", email: createdFor });
    navigate("/login");
  }

  async function onSubmit(e: FormEvent) {
    e.preventDefault();
    if (pending) return;
    setFormError(null);
    const errors = validate(mode, name, email, password);
    setFieldErrors(errors);
    if (Object.keys(errors).length > 0) return;

    setPending(true);
    try {
      if (isLogin) {
        await login(email.trim(), password);
        navigate("/", true);
      } else {
        await register(email.trim(), password, name.trim());
        setCreatedFor(email.trim());
      }
    } catch (err) {
      const result = describe(err, mode);
      setFormError(result.form ?? null);
      setFieldErrors(result.fields ?? {});
    } finally {
      setPending(false);
    }
  }

  return (
    <div className="auth">
      <section className="auth-aside" aria-labelledby="auth-pitch">
        <div className="auth-brand">
          <LogoMark size={32} />
          <span className="logo-text">AI Virtual Workforce</span>
        </div>
        <h1 id="auth-pitch" className="auth-pitch">
          Hand a business task to a team of AI agents.
        </h1>
        <p className="auth-lede">
          A manager plans the work, specialists carry it out, and QA checks the result before you see it.
        </p>
        <Roster />
      </section>

      <section className="auth-panel">
        <div className="auth-panel-top">
          <ThemeToggle />
        </div>
        {createdFor !== null ? (
          <div className="auth-form">
            <AccountCreated email={createdFor} onContinue={goToSignIn} />
          </div>
        ) : (
        <form className="auth-form" onSubmit={onSubmit} noValidate aria-labelledby="auth-title">
          <h2 id="auth-title" className="auth-title">
            {isLogin ? "Sign in" : "Create your account"}
          </h2>

          {isLogin && flash?.kind === "account-created" && (
            <p className="form-ok" role="status">
              Account created. Sign in to continue.
            </p>
          )}

          {formError && (
            <p className="form-error" role="alert">
              {formError}
            </p>
          )}

          {!isLogin && (
            <div className="field">
              <label htmlFor={ids.name}>Name</label>
              <input
                id={ids.name}
                name="name"
                autoComplete="name"
                value={name}
                onChange={(e) => setName(e.target.value)}
                aria-invalid={fieldErrors.name ? true : undefined}
                aria-describedby={fieldErrors.name ? `${ids.name}-error` : undefined}
              />
              {fieldErrors.name && (
                <p id={`${ids.name}-error`} className="field-error">
                  {fieldErrors.name}
                </p>
              )}
            </div>
          )}

          <div className="field">
            <label htmlFor={ids.email}>Email</label>
            <input
              id={ids.email}
              name="email"
              type="email"
              autoComplete="email"
              value={email}
              onChange={(e) => setEmail(e.target.value)}
              aria-invalid={fieldErrors.email ? true : undefined}
              aria-describedby={fieldErrors.email ? `${ids.email}-error` : undefined}
            />
            {fieldErrors.email && (
              <p id={`${ids.email}-error`} className="field-error">
                {fieldErrors.email}
              </p>
            )}
          </div>

          <div className="field">
            <label htmlFor={ids.password}>Password</label>
            <input
              id={ids.password}
              name="password"
              type="password"
              autoComplete={isLogin ? "current-password" : "new-password"}
              value={password}
              onChange={(e) => setPassword(e.target.value)}
              aria-invalid={fieldErrors.password ? true : undefined}
              aria-describedby={`${ids.password}-hint`}
            />
            {fieldErrors.password ? (
              <p id={`${ids.password}-hint`} className="field-error">
                {fieldErrors.password}
              </p>
            ) : (
              !isLogin && (
                <p id={`${ids.password}-hint`} className="field-hint">
                  At least 8 characters.
                </p>
              )
            )}
          </div>

          <button type="submit" className="button button-primary button-block" disabled={pending}>
            {pending ? (isLogin ? "Signing in…" : "Creating account…") : isLogin ? "Sign in" : "Create account"}
          </button>

          <p className="auth-switch">
            {isLogin ? "New here?" : "Already have an account?"}{" "}
            <Link to={isLogin ? "/register" : "/login"}>{isLogin ? "Create an account" : "Sign in"}</Link>
          </p>
        </form>
        )}
      </section>
    </div>
  );
}
