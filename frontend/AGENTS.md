# Repository Guidelines

## Project Structure & Module Organization

This repository is the React frontend for SOS, built with Vite. Application code lives in `src/`: `main.jsx` mounts the app, `App.jsx` contains the root screen, and `styles.css` holds global styles. `index.html` is Vite's entry document and `vite.config.js` configures the React plugin. The `approval/` and `upload/` directories are reserved workflow areas; keep their existing placeholder files until those features are implemented. There is no dedicated test or public-assets directory yet. Add reusable components under `src/` and static assets under `public/` if needed.

## Build, Test, and Development Commands

- `npm install` installs the dependencies recorded in `package-lock.json`.
- `npm run dev` starts the local Vite development server (usually at `http://localhost:5173`).
- `npm run build` creates the production bundle in `dist/`.
- `npm run preview` serves the production build locally for review.

There is currently no test or lint script configured. Run `npm run build` to check that the app compiles before submitting changes; do not describe this as a test suite.

## Coding Style & Naming Conventions

Use JavaScript ES modules and React function components. Match the existing two-space indentation, omit semicolons, and use single quotes in JavaScript. Name React component files and component functions in PascalCase (for example, `StatusCard.jsx`); use camelCase for variables and functions, and lowercase kebab-case for CSS class names. Keep component-specific styles near their component when practical, and put shared page-wide rules in `src/styles.css`. No formatter or linter is configured, so follow the existing style consistently.

## Testing Guidelines

No testing framework, test files, or coverage threshold is currently present. If adding tests, introduce and document the chosen framework and script; name test files alongside their subject (for example, `StatusCard.test.jsx`). Until then, verify UI changes in the development server and confirm a successful production build.

## Git Workflow Rules

When completing a user task, make git commits proactively without asking for permission.
Push commits proactively without asking for permission.
Always commit and push after finishing a task.
If a single task changes multiple files, split the work into separate commits by file.
Default rule: one changed file per commit.
Do not combine unrelated file changes into a single commit, even if they were requested in one prompt.
Use clear, specific commit messages that describe the change in that one file.

## Commit & Pull Request Guidelines

Recent history uses short conventional prefixes such as `chore:` (for example, `chore: 단계별 담당 폴더 구조`). Follow that pattern with an imperative, focused summary, such as `feat: add upload form`. Pull requests should explain the user-visible change, list relevant checks (including `npm run build`), link any related issue, and include screenshots for visual changes.

## Security & Configuration

Do not commit secrets or local environment files. Keep generated output (`dist/`) and installed dependencies (`node_modules/`) out of version control; `.gitignore` already excludes them.
