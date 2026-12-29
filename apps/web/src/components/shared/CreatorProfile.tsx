import Image from "next/image";
import { Globe, Mail } from "lucide-react";

import { project } from "@/project.config";

export default function CreatorProfile() {
  return (
    <div className="mx-auto max-w-sm rounded-2xl border border-gray-200 dark:border-gray-700 bg-white dark:bg-gray-900 shadow-lg p-6 flex flex-col items-center gap-4">
      {/* Avatar */}
      {project.photo && (
      <div className="w-16 h-16 rounded-full overflow-hidden ring-2 ring-indigo-400 dark:ring-cyan-400">
        <Image
          src={project.photo}
          alt={project.author}
          width={64}
          height={64}
          className="object-cover w-full h-full"
          priority
        />
      </div>
      )}

      {/* Role badge */}
      <div className="flex flex-wrap justify-center gap-2">
        {project.roles.map((role) => (
          <span
            key={role}
            className="text-xs font-medium px-2.5 py-0.5 rounded-full bg-indigo-100 dark:bg-indigo-900 text-indigo-700 dark:text-indigo-300"
          >
            {role}
          </span>
        ))}
      </div>

      {/* Name */}
      <h3 className="text-lg font-semibold text-gray-900 dark:text-white">
        {project.author}
      </h3>

      {/* Email */}
      {project.contactEmail && (
      <a
        href={`mailto:${project.contactEmail}`}
        className="flex items-center gap-2 text-sm text-gray-500 dark:text-gray-400 hover:text-indigo-500 dark:hover:text-cyan-400 transition-colors"
      >
        <Mail size={14} />
        {project.contactEmail}
      </a>
      )}

      {/* Social links */}
      <div className="flex items-center gap-4 mt-1">
        {/* Website */}
        {project.links.website && (
        <a
          href={project.links.website}
          target="_blank"
          rel="noopener noreferrer"
          aria-label="Website"
          className="text-gray-500 dark:text-gray-400 hover:text-indigo-500 dark:hover:text-cyan-400 transition-colors"
        >
          <Globe size={18} />
        </a>
        )}

        {/* GitHub */}
        {project.links.github && (
        <a
          href={project.links.github}
          target="_blank"
          rel="noopener noreferrer"
          aria-label="GitHub"
          className="text-gray-500 dark:text-gray-400 hover:text-indigo-500 dark:hover:text-cyan-400 transition-colors"
        >
          <svg width="18" height="18" viewBox="0 0 24 24" fill="currentColor" aria-hidden="true">
            <path d="M12 0C5.374 0 0 5.373 0 12c0 5.302 3.438 9.8 8.207 11.387.599.111.793-.261.793-.577v-2.234c-3.338.726-4.033-1.416-4.033-1.416-.546-1.387-1.333-1.756-1.333-1.756-1.089-.745.083-.729.083-.729 1.205.084 1.839 1.237 1.839 1.237 1.07 1.834 2.807 1.304 3.492.997.107-.775.418-1.305.762-1.604-2.665-.305-5.467-1.334-5.467-5.931 0-1.311.469-2.381 1.236-3.221-.124-.303-.535-1.524.117-3.176 0 0 1.008-.322 3.301 1.23A11.509 11.509 0 0112 5.803c1.02.005 2.047.138 3.006.404 2.291-1.552 3.297-1.23 3.297-1.23.653 1.653.242 2.874.118 3.176.77.84 1.235 1.911 1.235 3.221 0 4.609-2.807 5.624-5.479 5.921.43.372.823 1.102.823 2.222v3.293c0 .319.192.694.801.576C20.566 21.797 24 17.3 24 12c0-6.627-5.373-12-12-12z" />
          </svg>
        </a>
        )}

        {/* ORCID */}
        {project.links.orcid && (
        <a
          href={project.links.orcid}
          target="_blank"
          rel="noopener noreferrer"
          aria-label="ORCID"
          className="text-gray-500 dark:text-gray-400 hover:text-indigo-500 dark:hover:text-cyan-400 transition-colors"
        >
          <svg width="18" height="18" viewBox="0 0 24 24" fill="currentColor" aria-hidden="true">
            <path d="M12 0C5.372 0 0 5.372 0 12s5.372 12 12 12 12-5.372 12-12S18.628 0 12 0zM7.369 4.378c.525 0 .947.431.947.947s-.422.947-.947.947a.95.95 0 01-.947-.947c0-.525.422-.947.947-.947zm-.722 3.038h1.444v10.041H6.647V7.416zm3.562 0h3.9c3.712 0 5.344 2.653 5.344 5.025 0 2.578-2.016 5.016-5.325 5.016h-3.919V7.416zm1.444 1.303v7.444h2.297c3.272 0 3.972-2.484 3.972-3.722 0-2.016-1.284-3.722-3.972-3.722h-2.297z" />
          </svg>
        </a>
        )}

        {/* Twitter / X */}
        {project.links.twitter && (
        <a
          href={project.links.twitter}
          target="_blank"
          rel="noopener noreferrer"
          aria-label="Twitter / X"
          className="text-gray-500 dark:text-gray-400 hover:text-indigo-500 dark:hover:text-cyan-400 transition-colors"
        >
          <svg width="18" height="18" viewBox="0 0 24 24" fill="currentColor" aria-hidden="true">
            <path d="M18.244 2.25h3.308l-7.227 8.26 8.502 11.24H16.17l-5.214-6.817L4.99 21.75H1.68l7.73-8.835L1.254 2.25H8.08l4.713 6.231zm-1.161 17.52h1.833L7.084 4.126H5.117z" />
          </svg>
        </a>
        )}

        {/* LinkedIn */}
        {project.links.linkedin && (
        <a
          href={project.links.linkedin}
          target="_blank"
          rel="noopener noreferrer"
          aria-label="LinkedIn"
          className="text-gray-500 dark:text-gray-400 hover:text-indigo-500 dark:hover:text-cyan-400 transition-colors"
        >
          <svg width="18" height="18" viewBox="0 0 24 24" fill="currentColor" aria-hidden="true">
            <path d="M20.447 20.452h-3.554v-5.569c0-1.328-.027-3.037-1.852-3.037-1.853 0-2.136 1.445-2.136 2.939v5.667H9.351V9h3.414v1.561h.046c.477-.9 1.637-1.85 3.37-1.85 3.601 0 4.267 2.37 4.267 5.455v6.286zM5.337 7.433a2.062 2.062 0 01-2.063-2.065 2.064 2.064 0 112.063 2.065zm1.782 13.019H3.555V9h3.564v11.452zM22.225 0H1.771C.792 0 0 .774 0 1.729v20.542C0 23.227.792 24 1.771 24h20.451C23.2 24 24 23.227 24 22.271V1.729C24 .774 23.2 0 22.222 0h.003z" />
          </svg>
        </a>
        )}
      </div>
    </div>
  );
}

