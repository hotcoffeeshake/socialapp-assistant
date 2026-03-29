import type { ButtonHTMLAttributes, ReactNode } from 'react';

type ButtonProps = ButtonHTMLAttributes<HTMLButtonElement> & {
  tone?: 'primary' | 'secondary' | 'ghost';
  children: ReactNode;
};

export function Button({ tone = 'primary', className = '', children, ...props }: ButtonProps) {
  return (
    <button {...props} className={`button button-${tone} ${className}`.trim()}>
      {children}
    </button>
  );
}
