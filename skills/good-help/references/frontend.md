# Frontend

## Contents
- Structure and components
- State and data fetching
- Forms and validation
- Accessibility
- Performance
- Styling and design systems
- Security
- Testing the frontend

## Structure and components

- Co-locate by feature: a feature's components, hooks, API calls, styles and tests live together. Keep route and page files thin.
- Split components into **UI primitives** (button, input, dialog), which have no business logic and are reused everywhere, and **feature components**, which compose primitives and know about the domain.
- Keep components small and focused. When a component needs a long prop list or many boolean flags, use composition (children or slots) instead.
- Derive values instead of syncing them with effects. In React, most `useEffect` + `setState` pairs are derived state in disguise.
- Name event props after what happened (`onSubmit`, `onSelect`), not after what the parent will do with it.

## State and data fetching

Classify state before choosing where it lives:

| Kind | Where |
| --- | --- |
| Server data (cache of the backend) | a query library (TanStack Query, SWR, RTK Query, Apollo) or framework loaders / server components |
| URL state (filters, tabs, pagination) | the URL search params, so pages can be shared and reloaded |
| Form state | a form library (React Hook Form, VeeValidate, Superforms) or native forms + server actions |
| Local UI state | component state |
| Truly global client state (theme, session) | context or a small store (Zustand, Pinia, signals) |

- Do not copy server data into a global store. That creates two sources of truth.
- Handle all four states of a request: loading, error, empty and success. Use skeletons rather than spinners for layout stability.
- Type API responses from the backend contract (OpenAPI codegen, tRPC, GraphQL codegen) and validate them at runtime when the backend is untrusted.
- Treat optimistic updates as a UX choice, and always include a rollback path.

## Forms and validation

- Share one schema (Zod, Valibot, Yup) between client and server where possible. Client validation is for UX; server validation is for correctness.
- Labels are real `<label>` elements. Errors are announced (`aria-describedby`, `aria-invalid`) and appear next to the field.
- Disable double submission and show progress. Keep user input after an error.

## Accessibility

Aim for WCAG 2.2 AA. It is a legal requirement in many places, and it makes the UI better for everyone.

- Prefer semantic HTML (`button`, `a`, `nav`, `main`, `dialog`) over `div` with handlers. Native elements give you keyboard support and roles for free.
- Everything has to work with the keyboard alone, with a visible focus ring. Manage focus on route change and inside modals (trap focus, then restore it).
- Text contrast is at least 4.5:1. Never use color as the only signal.
- Meaningful images get `alt` text; decorative images get `alt=""`. Icon-only buttons get an accessible name.
- Respect `prefers-reduced-motion` and `prefers-color-scheme`.
- Lint with `eslint-plugin-jsx-a11y` (or the framework equivalent) and test with axe (`@axe-core/playwright`, `vitest-axe`).

## Performance

Track the Core Web Vitals: LCP < 2.5s, INP < 200ms, CLS < 0.1.

- Ship less JavaScript: server rendering or server components where the framework supports them, code splitting by route, lazy loading for below-the-fold and heavy widgets.
- Images: modern formats (AVIF/WebP), explicit `width`/`height`, `loading="lazy"` except for the LCP image, responsive `srcset`.
- Fonts: `font-display: swap`, preload the critical font, subset when possible.
- Avoid layout thrash and long tasks. Virtualise long lists.
- Set a bundle size budget (`size-limit`, Lighthouse CI budgets) and check it in CI. See `ci-benchmarks.md`.

## Styling and design systems

- Use design tokens (CSS custom properties) for color, spacing, radius and typography. Avoid magic numbers in components.
- Use one styling approach per project: Tailwind, CSS Modules or a CSS-in-JS library, never a mix.
- Build responsive layouts mobile-first. Use container queries for components that live in different widths.
- Avoid the generic template look (centered hero, purple gradient, three feature cards with emoji icons) unless the user asked for it. Take visual direction from the product's brand.

## Security

- Never inject untrusted HTML (`dangerouslySetInnerHTML`, `v-html`, `{@html}`). If you must, sanitise it with DOMPurify.
- Send a Content Security Policy. Avoid inline scripts.
- Never keep tokens in `localStorage`. Prefer HttpOnly cookies with CSRF protection.
- Anything shipped to the browser is public: no secrets in env vars with the `NEXT_PUBLIC_`/`VITE_` prefixes.

## Testing the frontend

- **Unit tests** for pure logic and hooks (Vitest or Jest).
- **Component tests** with Testing Library: query by role or label as a user would, and assert on what the user sees, not on implementation details or class names.
- **E2E tests** with Playwright for critical journeys (sign up, checkout), one per acceptance criterion of critical specs. Run them in CI against a production build.
- Mock the network at the boundary (MSW), not by mocking your own modules.
- Use visual regression (Playwright screenshots, Chromatic) for design-system components.
