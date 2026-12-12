import { useEffect, type ReactNode } from "react";
import {
  IconAlertTriangle,
  IconCheckCircle,
  IconInfo,
  IconX,
} from "./Icons";

export type StatusTone = "ok" | "warn" | "danger" | "info" | "neutral";

interface AppHeaderProps {
  title?: string;
  subtitle?: string;
  navLinkHref?: string;
  navLinkLabel?: string;
  rightSlot?: ReactNode;
}

export function AppHeader({
  title = "ANVAYA",
  navLinkHref,
  navLinkLabel,
  rightSlot,
}: AppHeaderProps) {
  return (
    <header className="topbar">
      <div className="brand">
        <div className="brand-text">
          <h1>
            {title.toUpperCase() === "ANVAYA" ? (
              <>
                ANVA<span className="brand-wordmark-coral">YA</span>
              </>
            ) : (
              title
            )}
          </h1>
        </div>
      </div>
      <div className="topbar-meta">
        {navLinkHref && navLinkLabel ? (
          <a className="topbar-route-link" href={navLinkHref}>
            {navLinkLabel}
          </a>
        ) : null}
        {rightSlot}
      </div>
    </header>
  );
}

interface StatusBadgeProps {
  tone: StatusTone;
  children: ReactNode;
  icon?: ReactNode;
  preserveCase?: boolean;
  className?: string;
}

export function StatusBadge({
  tone,
  children,
  icon,
  preserveCase = false,
  className = "",
}: StatusBadgeProps) {
  return (
    <span
      className={`badge badge-${tone} ${preserveCase ? "badge-preserve-case" : ""} ${className}`.trim()}
    >
      {icon && <span className="badge-icon">{icon}</span>}
      <span>{children}</span>
    </span>
  );
}

interface AlertBannerProps {
  tone: "ok" | "warn" | "danger" | "info";
  role?: "alert" | "status" | "region";
  ariaLabel?: string;
  title?: string;
  children: ReactNode;
  actions?: ReactNode;
  className?: string;
}

export function AlertBanner({
  tone,
  role,
  ariaLabel,
  title,
  children,
  actions,
  className = "",
}: AlertBannerProps) {
  const Icon =
    tone === "danger"
      ? IconAlertTriangle
      : tone === "ok"
        ? IconCheckCircle
        : tone === "warn"
          ? IconAlertTriangle
          : IconInfo;

  return (
    <div
      className={`ui-alert ui-alert-${tone} ${className}`.trim()}
      role={role}
      aria-label={ariaLabel}
    >
      <div className="ui-alert-icon" aria-hidden="true">
        <Icon size={18} />
      </div>
      <div className="ui-alert-body">
        {title && <strong className="ui-alert-title">{title}</strong>}
        <div className="ui-alert-text">{children}</div>
      </div>
      {actions && <div className="ui-alert-actions">{actions}</div>}
    </div>
  );
}

interface EmptyStateProps {
  icon?: ReactNode;
  title: string;
  description?: string;
  action?: ReactNode;
}

export function EmptyState({ icon, title, description, action }: EmptyStateProps) {
  return (
    <div className="empty-state-box">
      {icon && (
        <div className="empty-state-icon" aria-hidden="true">
          {icon}
        </div>
      )}
      <p className="empty-state-title">{title}</p>
      {description && <p className="empty-state-desc">{description}</p>}
      {action && <div className="empty-state-action">{action}</div>}
    </div>
  );
}

export function SkeletonPanel({ rows = 4, label = "Loading" }: { rows?: number; label?: string }) {
  return (
    <div className="panel skeleton-panel" aria-busy="true" aria-label={label}>
      <div className="skeleton-line skeleton-title" />
      <div className="skeleton-grid">
        {Array.from({ length: rows }).map((_, i) => (
          <div key={i} className="skeleton-line" />
        ))}
      </div>
    </div>
  );
}

interface ConfirmDialogProps {
  open: boolean;
  title: string;
  description: string;
  confirmLabel: string;
  cancelLabel?: string;
  danger?: boolean;
  busy?: boolean;
  onConfirm: () => void;
  onCancel: () => void;
  children?: ReactNode;
}

export function ConfirmDialog({
  open,
  title,
  description,
  confirmLabel,
  cancelLabel = "Cancel",
  danger = false,
  busy = false,
  onConfirm,
  onCancel,
  children,
}: ConfirmDialogProps) {
  useEffect(() => {
    if (!open) return;
    function onKeyDown(e: KeyboardEvent) {
      if (e.key === "Escape" && !busy) {
        onCancel();
      }
    }
    window.addEventListener("keydown", onKeyDown);
    return () => window.removeEventListener("keydown", onKeyDown);
  }, [open, busy, onCancel]);

  if (!open) return null;

  return (
    <div
      className="ui-dialog-backdrop"
      role="presentation"
      onClick={(e) => {
        if (e.target === e.currentTarget && !busy) onCancel();
      }}
    >
      <div
        className="ui-dialog"
        role="dialog"
        aria-modal="true"
        aria-labelledby="ui-dialog-title"
      >
        <div className="ui-dialog-header">
          <h3 id="ui-dialog-title">{title}</h3>
          <button
            type="button"
            className="btn-icon"
            onClick={onCancel}
            disabled={busy}
            aria-label="Close dialog"
          >
            <IconX size={16} />
          </button>
        </div>
        <p className="ui-dialog-desc">{description}</p>
        {children}
        <div className="ui-dialog-footer">
          <button type="button" className="btn" onClick={onCancel} disabled={busy}>
            {cancelLabel}
          </button>
          <button
            type="button"
            className={`btn ${danger ? "btn-danger" : "btn-primary"}`}
            onClick={onConfirm}
            disabled={busy}
          >
            {confirmLabel}
          </button>
        </div>
      </div>
    </div>
  );
}

export interface ToastMessage {
  id: string;
  tone: "ok" | "warn" | "danger" | "info";
  message: string;
}

export function ToastList({
  toasts,
  onDismiss,
}: {
  toasts: readonly ToastMessage[];
  onDismiss: (id: string) => void;
}) {
  if (toasts.length === 0) return null;
  return (
    <div className="ui-toast-stack" aria-live="polite" aria-label="Notifications">
      {toasts.map((t) => (
        <div key={t.id} className={`ui-toast ui-toast-${t.tone}`}>
          <span>{t.message}</span>
          <button
            type="button"
            className="btn-icon"
            onClick={() => onDismiss(t.id)}
            aria-label="Dismiss notification"
          >
            <IconX size={14} />
          </button>
        </div>
      ))}
    </div>
  );
}
