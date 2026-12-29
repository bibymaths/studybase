/**
 * Project details shown in the web app: name, maintainer and links.
 *
 * scripts/init_project.py sets ``name``, ``author`` and ``contactEmail`` for a
 * new project and clears the photo and links; fill those in by hand.  Empty
 * links are not shown.
 */
export const project = {
  // PROJECT_NAME in infra/.env overrides this.
  name: process.env.NEXT_PUBLIC_PROJECT_NAME || "Studybase",
  description: "A data catalogue for multi-omics studies",
  docsUrl: "https://bibymaths.github.io/studybase/",
  author: "Abhinav Mishra",
  contactEmail: "mishraabhinav36@gmail.com",
  /** Path under apps/web/public, or "" for no photo. */
  photo: "/photo.png",
  roles: ["Developer", "Maintainer", "Curator"],
  links: {
    website: "https://bibymaths.github.io",
    github: "https://github.com/bibymaths",
    orcid: "https://orcid.org/0009-0005-3179-7408",
    twitter: "https://twitter.com/shadytoyou",
    linkedin: "https://linkedin.com/in/bibymaths",
  },
};
