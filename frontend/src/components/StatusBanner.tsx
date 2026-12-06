export function StatusBanner({
  kind,
  message,
}: {
  kind: "error" | "success" | "info";
  message: string;
}) {
  const cls =
    kind === "error"
      ? "alert alert-error"
      : kind === "success"
        ? "alert alert-success"
        : "alert alert-info";

  return (
    <div
      className={cls}
      role={kind === "error" ? "alert" : "status"}
      aria-live={kind === "error" ? "assertive" : "polite"}
    >
      {message}
    </div>
  );
}
