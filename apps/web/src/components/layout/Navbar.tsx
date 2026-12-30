"use client";

import { project } from "@/project.config";
import Image from "next/image";
import Link from "next/link";
import { useRouter } from "next/navigation";
import { useTheme } from "next-themes";
import { useEffect, useState } from "react";
import { Sun, Moon } from "lucide-react";

export default function Navbar() {
  const { resolvedTheme, setTheme } = useTheme();
  const [mounted, setMounted] = useState(false);
  const [user, setUser] = useState<{ username: string; role: string } | null>(null);
  const router = useRouter();
  const linkClass =
    "text-sm font-medium text-gray-600 dark:text-gray-300 hover:text-indigo-500 dark:hover:text-cyan-400 transition-colors";

  useEffect(() => {
    setMounted(true);
    const load = () =>
      fetch("/api/auth/me")
        .then((res) => (res.ok ? res.json() : null))
        .then(setUser)
        .catch(() => setUser(null));
    load();
    window.addEventListener("studybase:auth", load);
    return () => window.removeEventListener("studybase:auth", load);
  }, []);

  async function logout() {
    await fetch("/api/auth/logout", { method: "POST" });
    setUser(null);
    router.push("/");
    router.refresh();
  }

  return (
    <nav className="sticky top-0 z-50 w-full border-b border-gray-200 dark:border-gray-800 bg-white/80 dark:bg-gray-950/80 backdrop-blur-sm">
      <div className="mx-auto max-w-7xl px-4 sm:px-6 lg:px-8">
        <div className="flex h-16 items-center justify-between">
          {/* Logo */}
          <Link href="/" className="flex items-center gap-2">
            <Image src="/logo.svg" alt="" width={28} height={28} priority />
            <span className="text-xl font-bold bg-gradient-to-r from-cyan-400 to-indigo-500 bg-clip-text text-transparent">
              {project.name}
            </span>
          </Link>

          {/* Nav Links + Theme Toggle */}
          <div className="flex items-center gap-6">
            <Link
              href={project.docsUrl}
              className="text-sm font-medium text-gray-600 dark:text-gray-300 hover:text-indigo-500 dark:hover:text-cyan-400 transition-colors"
            >
              Docs
            </Link>
            <Link
              href="/about"
              className="text-sm font-medium text-gray-600 dark:text-gray-300 hover:text-indigo-500 dark:hover:text-cyan-400 transition-colors"
            >
              About
            </Link>

            {/* Login state: curators and admins see the curation dashboard */}
            {user && user.role !== "viewer" && (
              <Link href="/admin/curation" className={linkClass}>
                Curation
              </Link>
            )}
            {user ? (
              <button onClick={logout} className={linkClass} title={`${user.username} (${user.role})`}>
                Log out
              </button>
            ) : (
              <Link href="/login" className={linkClass}>
                Log in
              </Link>
            )}

            {/* Theme Toggle */}
            {mounted && (
              <button
                onClick={() => setTheme(resolvedTheme === "dark" ? "light" : "dark")}
                aria-label="Toggle theme"
                className="rounded-full p-2 text-gray-500 dark:text-gray-400 hover:bg-gray-100 dark:hover:bg-gray-800 transition-colors"
              >
                {resolvedTheme === "dark" ? (
                  <Sun size={18} />
                ) : (
                  <Moon size={18} />
                )}
              </button>
            )}
          </div>
        </div>
      </div>
    </nav>
  );
}
