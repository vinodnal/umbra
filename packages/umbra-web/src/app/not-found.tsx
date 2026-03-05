import Link from 'next/link';

export default function NotFound() {
  return (
    <div className="flex h-full flex-col items-center justify-center gap-4 text-center">
      <p className="text-6xl font-bold text-umbra-500/40">404</p>
      <h1 className="text-xl font-semibold text-slate-300">Page not found</h1>
      <Link
        href="/"
        className="rounded-lg bg-umbra-600 px-4 py-2 text-sm font-medium text-white hover:bg-umbra-500"
      >
        Go to Dashboard
      </Link>
    </div>
  );
}
