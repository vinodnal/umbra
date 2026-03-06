'use client';

import * as TabsPrimitive from '@radix-ui/react-tabs';
import { motion } from 'framer-motion';
import * as React from 'react';

import { cn } from '@/lib/utils';

// ── Internal context ─────────────────────────────────────────────────────────
// Shares the active tab value + a per-instance layoutId down to triggers so
// the sliding indicator knows which pill to render and doesn't cross-animate
// between multiple Tabs instances on the same page.
const TabsCtx = React.createContext<{ active: string; layoutId: string }>({
  active: '',
  layoutId: 'tab-indicator',
});

// ── Tabs ─────────────────────────────────────────────────────────────────────
// Wraps the Radix root so we can track active value in React state and expose
// it via context. Handles both controlled (value) and uncontrolled (defaultValue).
const Tabs = React.forwardRef<
  React.ElementRef<typeof TabsPrimitive.Root>,
  React.ComponentPropsWithoutRef<typeof TabsPrimitive.Root>
>(({ defaultValue, value, onValueChange, children, ...props }, ref) => {
  const uid = React.useId();
  const layoutId = `tab-indicator-${uid}`;

  const [active, setActive] = React.useState<string>(
    value ?? defaultValue ?? '',
  );

  // Stay in sync when used as a controlled component
  React.useEffect(() => {
    if (value !== undefined) setActive(value);
  }, [value]);

  const handleChange = React.useCallback(
    (val: string) => {
      setActive(val);
      onValueChange?.(val);
    },
    [onValueChange],
  );

  return (
    <TabsCtx.Provider value={{ active, layoutId }}>
      <TabsPrimitive.Root
        ref={ref}
        value={active}
        onValueChange={handleChange}
        {...props}
      >
        {children}
      </TabsPrimitive.Root>
    </TabsCtx.Provider>
  );
});
Tabs.displayName = 'Tabs';

// ── TabsList ──────────────────────────────────────────────────────────────────
const TabsList = React.forwardRef<
  React.ElementRef<typeof TabsPrimitive.List>,
  React.ComponentPropsWithoutRef<typeof TabsPrimitive.List>
>(({ className, ...props }, ref) => (
  <TabsPrimitive.List
    ref={ref}
    className={cn(
      'relative inline-flex h-10 items-center justify-center rounded-md bg-gray-100 p-1 text-gray-500 dark:bg-gray-800 dark:text-gray-400',
      className,
    )}
    {...props}
  />
));
TabsList.displayName = TabsPrimitive.List.displayName;

// ── TabsTrigger ───────────────────────────────────────────────────────────────
// Renders a shared-layout motion.div (the sliding pill) when active.
const TabsTrigger = React.forwardRef<
  React.ElementRef<typeof TabsPrimitive.Trigger>,
  React.ComponentPropsWithoutRef<typeof TabsPrimitive.Trigger>
>(({ className, value, children, ...props }, ref) => {
  const { active, layoutId } = React.useContext(TabsCtx);
  const isActive = active === value;

  return (
    <TabsPrimitive.Trigger
      ref={ref}
      value={value}
      className={cn(
        'relative inline-flex items-center justify-center whitespace-nowrap rounded-sm px-3 py-1.5 text-sm font-medium ring-offset-background transition-colors focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring focus-visible:ring-offset-2 disabled:pointer-events-none disabled:opacity-50 text-muted-foreground data-[state=active]:text-foreground',
        className,
      )}
      {...props}
    >
      {isActive && (
        <motion.div
          layoutId={layoutId}
          className='absolute inset-0 rounded-sm bg-white shadow-sm dark:bg-gray-900'
          transition={{ type: 'spring', stiffness: 400, damping: 32 }}
        />
      )}
      <span className='relative z-10 flex items-center'>{children}</span>
    </TabsPrimitive.Trigger>
  );
});
TabsTrigger.displayName = TabsPrimitive.Trigger.displayName;

// ── TabsContent ───────────────────────────────────────────────────────────────
// Fades + slides up on mount (Radix unmounts inactive content by default).
const TabsContent = React.forwardRef<
  React.ElementRef<typeof TabsPrimitive.Content>,
  React.ComponentPropsWithoutRef<typeof TabsPrimitive.Content>
>(({ className, children, ...props }, ref) => (
  <TabsPrimitive.Content
    ref={ref}
    className={cn(
      'mt-2 ring-offset-white focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-primary-500 focus-visible:ring-offset-2 dark:ring-offset-gray-900',
      className,
    )}
    {...props}
  >
    <motion.div
      initial={{ opacity: 0, y: 6 }}
      animate={{ opacity: 1, y: 0 }}
      transition={{ duration: 0.22, ease: [0.16, 1, 0.3, 1] }}
    >
      {children}
    </motion.div>
  </TabsPrimitive.Content>
));
TabsContent.displayName = TabsPrimitive.Content.displayName;

export { Tabs, TabsContent, TabsList, TabsTrigger };
