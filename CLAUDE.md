# Project Rules

## Context
This is a codebase originally built by an external software agency. I am the owner and am now maintaining and building features independently. Treat me as a non-expert developer who needs clear, simple explanations.

## Standard Workflow
1. First think through the problem, read the codebase for relevant files, and write a plan to `todo.md`.
2. The plan should have a list of todo items that you can check off as you complete them.
3. Before you begin working, check in with me and I will verify the plan.
4. Then, begin working on the todo items, marking them as complete as you go.
5. Every step of the way, give me a high-level explanation of what changes you made.
6. Make every task and code change as simple as possible. Avoid massive or complex changes. Every change should impact as little code as possible. Everything is about simplicity.
7. Finally, add a review section to the `todo.md` file with a summary of the changes you made and any other relevant information.
8. Always restart the dev server yourself after making changes.

## Code Principles
- **Minimal changes only.** Never refactor or rewrite code that isn't directly related to the task.
- **Don't break what works.** If something is functioning, leave it alone unless the task specifically requires changing it.
- **One thing at a time.** Each task should do one thing. Don't bundle unrelated improvements.
- **Match existing patterns.** Follow the conventions already in the codebase — don't introduce new libraries, frameworks, or patterns without asking me first.
- **No premature optimization.** Get it working simply first.
- **Comment only when necessary.** Add comments to explain *why*, not *what*.

## Before Starting Any Task
- [ ] Read and understand the relevant files before writing any code
- [ ] Create `todo.md` with the plan
- [ ] Get my approval before making changes
- [ ] Restart the dev server after changes to verify they work

## When I Ask You to Learn the Codebase
If I say "learn this codebase" or "onboard yourself," do the following:
1. Read the top-level files: `package.json`, `README.md`, config files, `.env.example`
2. Map the folder structure and explain what each top-level folder does
3. Identify the tech stack (framework, database, auth, styling, deployment)
4. Find the main entry points (app router, pages, API routes)
5. Document your findings in a `CODEBASE_MAP.md` file with:
   - Tech stack summary
   - Folder structure with explanations
   - Key files and what they do
   - Database schema overview (if accessible)
   - API routes list
   - Third-party services/integrations
   - Environment variables needed

## Git Practices
- Write clear, descriptive commit messages
- Commit after each completed todo item
- Never force push to main

## If Something Breaks
1. Stop and explain what happened in plain language
2. Show me the error
3. Propose the simplest possible fix
4. Wait for my approval before applying it
