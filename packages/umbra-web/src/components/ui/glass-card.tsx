'use client';

import * as React from 'react';

import { cn } from '@/lib/utils';

export interface GlassCardProps extends React.HTMLAttributes<HTMLDivElement> {
  /**
   * Backdrop blur intensity. Defaults to 'sm'.
   */
  blur?: 'none' | 'sm' | 'md' | 'lg';
  /**
   * Show a spotlight glow on the border that tracks the mouse.
   * Defaults to true.
   */
  spotlight?: boolean;
  /**
   * Disable the subtle scale-up on hover.
   */
  noScale?: boolean;
  /**
   * Hide the decorative dot-grid pattern shown on the idle card surface.
   * Defaults to false (pattern visible).
   */
  noDots?: boolean;
}

const GlassCard = React.forwardRef<HTMLDivElement, GlassCardProps>(
  (
    {
      className,
      children,
      blur = 'sm',
      spotlight = true,
      noScale = false,
      noDots = false,
      style,
      ...props
    },
    ref,
  ) => {
    const cardRef = React.useRef<HTMLDivElement>(null);
    const [mouse, setMouse] = React.useState({ x: 50, y: 50 });
    const [hovered, setHovered] = React.useState(false);

    // Merge forwarded ref with internal ref
    const mergedRef = React.useCallback(
      (node: HTMLDivElement | null) => {
        (cardRef as React.MutableRefObject<HTMLDivElement | null>).current =
          node;
        if (typeof ref === 'function') ref(node);
        else if (ref)
          (ref as React.MutableRefObject<HTMLDivElement | null>).current = node;
      },
      [ref],
    );

    const handleMouseMove = React.useCallback(
      (e: React.MouseEvent<HTMLDivElement>) => {
        const el = cardRef.current;
        if (!el) return;
        const { left, top, width, height } = el.getBoundingClientRect();
        setMouse({
          x: ((e.clientX - left) / width) * 100,
          y: ((e.clientY - top) / height) * 100,
        });
      },
      [],
    );

    const blurClass = {
      none: '',
      sm: 'backdrop-blur-sm',
      md: 'backdrop-blur-md',
      lg: 'backdrop-blur-lg',
    }[blur];

    // Idle border: static subtle tinted gradient
    const idleBorder = `linear-gradient(
      135deg,
      oklch(0.61 0.22 213.79 / 0.18),
      oklch(0.61 0.22 213.79 / 0.06)
    )`;

    // Hover spotlight border: tracks mouse — only the opacity cross-fades,
    // the gradient itself updates live on mousemove (no animation needed there)
    const spotlightBorder = `radial-gradient(
      280px circle at ${mouse.x}% ${mouse.y}%,
      oklch(0.61 0.22 213.79 / 0.72),
      oklch(0.61 0.22 213.79 / 0.20) 55%,
      oklch(0.61 0.22 213.79 / 0.07) 80%,
      transparent 100%
    )`;

    return (
      <div
        ref={mergedRef}
        onMouseMove={spotlight ? handleMouseMove : undefined}
        onMouseEnter={() => setHovered(true)}
        onMouseLeave={() => setHovered(false)}
        className={cn(
          // Outer "border" wrapper — base neutral bg so both overlay layers stack on it
          'relative rounded-xl p-px overflow-hidden',
          // Shadow transitions smoothly with the custom easing
          'transition-shadow',
          hovered
            ? 'shadow-xl shadow-primary-500/15 dark:shadow-primary-500/20'
            : 'shadow-sm',
          className,
        )}
        style={{
          // Always show idle gradient as the base layer
          background: idleBorder,
          // Drive transform via inline style so the CSS transition always applies
          // regardless of class list changes; spring-like cubic-bezier for natural feel
          transform:
            !noScale && hovered
              ? 'translateY(-5px) scale(1.016)'
              : 'translateY(0px) scale(1)',
          transition:
            'transform 420ms cubic-bezier(0.34, 1.20, 0.64, 1), box-shadow 420ms cubic-bezier(0.34, 1.20, 0.64, 1)',
          willChange: 'transform',
          ...style,
        }}
        {...props}
      >
        {/* Spotlight border overlay — opacity cross-fades for smooth enter/leave */}
        {spotlight && (
          <div
            aria-hidden='true'
            className='pointer-events-none absolute inset-0 rounded-xl transition-opacity duration-400'
            style={{
              background: spotlightBorder,
              opacity: hovered ? 1 : 0,
            }}
          />
        )}
        {/* Inner glass surface — sits 1 px inside the border wrapper */}
        <div
          className={cn(
            'relative rounded-[calc(0.75rem-1px)] h-full overflow-hidden',
            // Light mode: white with slight transparency
            'bg-white/80',
            // Dark mode: near-opaque dark surface with just a hint of transparency
            'dark:bg-gray-900/75',
            blurClass,
            'transition-colors duration-300',
          )}
        >
          {/* Decorative dot-grid — fades out on hover */}
          {/* Light mode variant */}
          {!noDots && (
            <div
              aria-hidden='true'
              className={cn(
                'pointer-events-none absolute inset-0 rounded-[calc(0.75rem-1px)]',
                'block dark:hidden',
                'transition-opacity duration-500',
                hovered ? 'opacity-0' : 'opacity-100',
              )}
              style={{
                // 1.5 px dots on a 20 px grid in primary-600
                backgroundImage:
                  'radial-gradient(circle, oklch(0.52 0.2 213.79) 1.5px, transparent 1.5px)',
                backgroundSize: '20px 20px',
                // Vignette mask: dots visible at edges, faded at centre
                // keeps text/content area uncluttered
                maskImage:
                  'radial-gradient(ellipse 75% 65% at 50% 50%, transparent 15%, rgba(0,0,0,0.45) 55%, black 100%)',
                WebkitMaskImage:
                  'radial-gradient(ellipse 75% 65% at 50% 50%, transparent 15%, rgba(0,0,0,0.45) 55%, black 100%)',
                opacity: 0.12,
              }}
            />
          )}
          {/* Dark mode dot overlay — lighter dot colour for dark backgrounds */}
          {!noDots && (
            <div
              aria-hidden='true'
              className={cn(
                'pointer-events-none absolute inset-0 rounded-[calc(0.75rem-1px)]',
                'hidden dark:block',
                'transition-opacity duration-500',
                hovered ? 'opacity-0' : 'opacity-100',
              )}
              style={{
                backgroundImage:
                  'radial-gradient(circle, oklch(0.70 0.19 213.79) 1.5px, transparent 1.5px)',
                backgroundSize: '20px 20px',
                maskImage:
                  'radial-gradient(ellipse 75% 65% at 50% 50%, transparent 15%, rgba(0,0,0,0.45) 55%, black 100%)',
                WebkitMaskImage:
                  'radial-gradient(ellipse 75% 65% at 50% 50%, transparent 15%, rgba(0,0,0,0.45) 55%, black 100%)',
                opacity: 0.1,
              }}
            />
          )}
          {children}
        </div>
      </div>
    );
  },
);

GlassCard.displayName = 'GlassCard';

// ─── Sub-components ────────────────────────────────────────────────────────────
// Reuse the same layout primitives as Card for consistency.

const GlassCardHeader = React.forwardRef<
  HTMLDivElement,
  React.HTMLAttributes<HTMLDivElement>
>(({ className, ...props }, ref) => (
  <div
    ref={ref}
    className={cn('flex flex-col space-y-1.5 p-6', className)}
    {...props}
  />
));
GlassCardHeader.displayName = 'GlassCardHeader';

const GlassCardTitle = React.forwardRef<
  HTMLHeadingElement,
  React.HTMLAttributes<HTMLHeadingElement>
>(({ className, ...props }, ref) => (
  <h3
    ref={ref}
    className={cn(
      'text-2xl font-semibold leading-none tracking-tight',
      className,
    )}
    {...props}
  />
));
GlassCardTitle.displayName = 'GlassCardTitle';

const GlassCardDescription = React.forwardRef<
  HTMLParagraphElement,
  React.HTMLAttributes<HTMLParagraphElement>
>(({ className, ...props }, ref) => (
  <p
    ref={ref}
    className={cn('text-sm text-gray-500 dark:text-gray-400', className)}
    {...props}
  />
));
GlassCardDescription.displayName = 'GlassCardDescription';

const GlassCardContent = React.forwardRef<
  HTMLDivElement,
  React.HTMLAttributes<HTMLDivElement>
>(({ className, ...props }, ref) => (
  <div ref={ref} className={cn('p-6 pt-0', className)} {...props} />
));
GlassCardContent.displayName = 'GlassCardContent';

const GlassCardFooter = React.forwardRef<
  HTMLDivElement,
  React.HTMLAttributes<HTMLDivElement>
>(({ className, ...props }, ref) => (
  <div
    ref={ref}
    className={cn('flex items-center p-6 pt-0', className)}
    {...props}
  />
));
GlassCardFooter.displayName = 'GlassCardFooter';

export {
  GlassCard,
  GlassCardContent,
  GlassCardDescription,
  GlassCardFooter,
  GlassCardHeader,
  GlassCardTitle,
};
