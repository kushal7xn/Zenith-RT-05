import type { ButtonHTMLAttributes } from "react";

type ButtonProps = ButtonHTMLAttributes<HTMLButtonElement> & {
  variant?: "primary" | "secondary" | "ghost" | "danger";
  size?: "default" | "small";
};

export function Button({ variant = "primary", size = "default", className = "", ...props }: ButtonProps) {
  return (
    <button
      className={`button button-${variant} ${size === "small" ? "button-small" : ""} ${className}`}
      {...props}
    />
  );
}
