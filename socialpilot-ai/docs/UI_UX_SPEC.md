# UI/UX Specification — SocialPilot AI

> **Document Status**: Comprehensive specification for Design System, Component Library, Layout Shells, Navigation, Responsive Rules, and Screens 1–20.  
> **Detail Scope**: Screens **1–5** (Marketing, Auth, Dashboard) and Part 1 Workspace screens (**16, 17, 19**) are specified in full implementation detail. Screens **6–15, 18, and 20** (Parts 2–4) are outlined with layout, access rules, core flows, and state models.

---

## 1. Design Principles

1. **Modern, Minimal, Clean Information Hierarchy**
   - Every screen establishes a clear primary focal point, secondary context, and tertiary actions.
   - Prefer whitespace, clear section dividers, and concise labels over decorative chrome.
2. **Consistent 4px / 8px Spatial Grid**
   - All padding, margins, gaps, icon sizes, and component heights snap to multiples of `4px` (with `8px` as the primary rhythm).
3. **Subtle Shadows & Rounded Cards**
   - Use hairline borders (`1px solid gray-200`) paired with subtle elevation (`shadow-xs` / `shadow-sm`) rather than heavy drop shadows.
   - Cards use `8px` (`rounded-lg`) or `12px` (`rounded-xl`) border radius.
4. **Clear, Bilingual-Ready Typography**
   - Support English and Nepali (Devanagari script) cleanly with generous line heights and legible body sizes (`14px` / `16px`).
5. **Responsive: Mobile to Desktop**
   - Designed for modest connectivity and mobile-first business owners in Nepal as well as desktop operators using multi-panel workflows.
6. **Restraint Over Flash**
   - No excessive gradients, no gratuitous animations or micro-interactions that delay task completion, and no oversized marketing headings inside the application workspace.
   - Transitions are functional (`150ms–200ms ease-out`) and respect `prefers-reduced-motion: reduce`.
7. **No Fake Functionality — Honest Empty States**
   - Never display placeholder metrics, mocked trends, or simulated success states for unconfigured features.
   - When real data does not exist (e.g., new business, no connected social account, unbuilt milestone module), render an honest, informative empty state with the exact next action required.
8. **Light Mode First, Dark Mode Ready**
   - Ship Light Mode as the default theme for Part 1 while binding all surfaces, text, borders, and semantic colors to CSS custom properties so Dark Mode can be enabled without component rewrites.

---

## 2. Color System

All colors are defined as CSS custom properties (`:root` for light mode, `.dark` / `[data-theme="dark"]` prepared for dark mode) and mapped into Tailwind CSS theme extensions.

### 2.1 Token Definitions (CSS Variables)

```css
:root {
  /* Primary — Deep Navy Scale (Sidebar, Headers, Primary Branding) */
  --color-primary-50: #EFF4FF;
  --color-primary-100: #DBE6FE;
  --color-primary-200: #BFD3FE;
  --color-primary-300: #93B4FD;
  --color-primary-400: #608CFA;
  --color-primary-500: #2563EB;
  --color-primary-600: #1D4ED8;
  --color-primary-700: #1E40AF;
  --color-primary-800: #1E3A5F;
  --color-primary-900: #112240;
  --color-primary-950: #0A1628;

  /* Accent / Action (Primary CTAs, Links, Focus Rings) */
  --color-accent-50: #EFF6FF;
  --color-accent-100: #DBEAFE;
  --color-accent-500: #3B82F6;
  --color-accent-600: #2563EB;
  --color-accent-700: #1D4ED8;

  /* Semantic */
  --color-success-50: #ECFDF5;
  --color-success-100: #D1FAE5;
  --color-success-500: #10B981;
  --color-success-600: #059669;
  --color-success-700: #047857;

  --color-warning-50: #FFFBEB;
  --color-warning-100: #FEF3C7;
  --color-warning-500: #F59E0B;
  --color-warning-600: #D97706;
  --color-warning-700: #B45309;

  --color-error-50: #FEF2F2;
  --color-error-100: #FEE2E2;
  --color-error-500: #EF4444;
  --color-error-600: #DC2626;
  --color-error-700: #B91C1C;

  --color-info-50: #EFF6FF;
  --color-info-100: #DBEAFE;
  --color-info-500: #3B82F6;
  --color-info-600: #2563EB;
  --color-info-700: #1D4ED8;

  /* Neutrals (Backgrounds, Borders, Text) */
  --color-gray-50: #F9FAFB;
  --color-gray-100: #F3F4F6;
  --color-gray-200: #E5E7EB;
  --color-gray-300: #D1D5DB;
  --color-gray-400: #9CA3AF;
  --color-gray-500: #6B7280;
  --color-gray-600: #4B5563;
  --color-gray-700: #374151;
  --color-gray-800: #1F2937;
  --color-gray-900: #111827;
  --color-gray-950: #030712;

  /* Surface Tokens (Light Mode) */
  --surface-primary: #FFFFFF;
  --surface-secondary: #F9FAFB;   /* gray-50 */
  --surface-tertiary: #F3F4F6;    /* gray-100 */
  --surface-elevated: #FFFFFF;
  --surface-sidebar: #0A1628;     /* primary-950 */
  --surface-sidebar-hover: #1E3A5F; /* primary-800 */

  /* Text & Border Semantic Aliases */
  --text-primary: #111827;        /* gray-900 */
  --text-secondary: #374151;      /* gray-700 */
  --text-muted: #6B7280;          /* gray-500 */
  --text-on-dark: #F9FAFB;        /* gray-50 */
  --border-default: #E5E7EB;      /* gray-200 */
  --border-strong: #D1D5DB;       /* gray-300 */
  --focus-ring: #3B82F6;          /* accent-500 */

  /* Elevation Shadows */
  --shadow-xs: 0 1px 2px 0 rgb(10 22 40 / 0.04);
  --shadow-sm: 0 1px 3px 0 rgb(10 22 40 / 0.08), 0 1px 2px -1px rgb(10 22 40 / 0.04);
  --shadow-md: 0 4px 6px -1px rgb(10 22 40 / 0.08), 0 2px 4px -2px rgb(10 22 40 / 0.04);
  --shadow-lg: 0 10px 15px -3px rgb(10 22 40 / 0.08), 0 4px 6px -4px rgb(10 22 40 / 0.04);
}

/* Dark Mode Tokens (Prepared for future activation) */
[data-theme="dark"],
.dark {
  --surface-primary: #0F172A;
  --surface-secondary: #0A1628;
  --surface-tertiary: #1E293B;
  --surface-elevated: #1E293B;
  --surface-sidebar: #060D18;
  --surface-sidebar-hover: #112240;

  --text-primary: #F9FAFB;
  --text-secondary: #D1D5DB;
  --text-muted: #9CA3AF;
  --border-default: #1E293B;
  --border-strong: #334155;

  --shadow-xs: 0 1px 2px 0 rgb(0 0 0 / 0.25);
  --shadow-sm: 0 1px 3px 0 rgb(0 0 0 / 0.35);
  --shadow-md: 0 4px 6px -1px rgb(0 0 0 / 0.4);
  --shadow-lg: 0 10px 15px -3px rgb(0 0 0 / 0.5);
}
```

### 2.2 Tailwind Theme Extension

```ts
// tailwind.config.ts (excerpt)
export default {
  darkMode: ['class', '[data-theme="dark"]'],
  theme: {
    extend: {
      colors: {
        primary: {
          50: 'var(--color-primary-50)',
          100: 'var(--color-primary-100)',
          200: 'var(--color-primary-200)',
          300: 'var(--color-primary-300)',
          400: 'var(--color-primary-400)',
          500: 'var(--color-primary-500)',
          600: 'var(--color-primary-600)',
          700: 'var(--color-primary-700)',
          800: 'var(--color-primary-800)',
          900: 'var(--color-primary-900)',
          950: 'var(--color-primary-950)',
        },
        accent: {
          50: 'var(--color-accent-50)',
          100: 'var(--color-accent-100)',
          500: 'var(--color-accent-500)',
          600: 'var(--color-accent-600)',
          700: 'var(--color-accent-700)',
        },
        success: {
          50: 'var(--color-success-50)',
          100: 'var(--color-success-100)',
          500: 'var(--color-success-500)',
          600: 'var(--color-success-600)',
          700: 'var(--color-success-700)',
        },
        warning: {
          50: 'var(--color-warning-50)',
          100: 'var(--color-warning-100)',
          500: 'var(--color-warning-500)',
          600: 'var(--color-warning-600)',
          700: 'var(--color-warning-700)',
        },
        error: {
          50: 'var(--color-error-50)',
          100: 'var(--color-error-100)',
          500: 'var(--color-error-500)',
          600: 'var(--color-error-600)',
          700: 'var(--color-error-700)',
        },
        info: {
          50: 'var(--color-info-50)',
          100: 'var(--color-info-100)',
          500: 'var(--color-info-500)',
          600: 'var(--color-info-600)',
          700: 'var(--color-info-700)',
        },
        surface: {
          primary: 'var(--surface-primary)',
          secondary: 'var(--surface-secondary)',
          tertiary: 'var(--surface-tertiary)',
          elevated: 'var(--surface-elevated)',
          sidebar: 'var(--surface-sidebar)',
        },
      },
      fontFamily: {
        sans: ["'Inter'", "'Noto Sans Devanagari'", 'system-ui', 'sans-serif'],
        mono: ["'JetBrains Mono'", 'ui-monospace', 'SFMono-Regular', 'monospace'],
      },
      boxShadow: {
        xs: 'var(--shadow-xs)',
        sm: 'var(--shadow-sm)',
        md: 'var(--shadow-md)',
        lg: 'var(--shadow-lg)',
      },
    },
  },
};
```

### 2.3 Usage Rules

| Role | Token | Example Usage |
|---|---|---|
| Sidebar background | `primary-950` (`#0A1628`) | Left app navigation rail |
| Sidebar active item | `primary-800` (`#1E3A5F`) + `accent-500` indicator | Highlighted nav link |
| Primary CTA button | `accent-500` (`#3B82F6`), hover `accent-600`, active `accent-700` | Submit, Save, Get Started |
| Focus ring | `ring-2 ring-accent-500 ring-offset-2` | All interactive elements on `:focus-visible` |
| Page background | `surface-secondary` (`gray-50`) | App workspace canvas |
| Card / panel | `surface-primary` (`#FFFFFF`) + `border-gray-200` | Dashboard cards, forms |
| Elevated surface | `surface-elevated` + `shadow-md` | Modals, dropdowns, popovers |
| Success state | `success-50` bg / `success-700` text / `success-500` icon | Connected account, saved toast |
| Warning state | `warning-50` bg / `warning-700` text / `warning-500` icon | 24h Meta window expiring, rate limit cooldown |
| Error state | `error-50` bg / `error-700` text / `error-500` icon | Validation errors, failed requests |
| Info state | `info-50` bg / `info-700` text / `info-500` icon | AI notice, milestone placeholder |

---

## 3. Typography

### 3.1 Font Stack
```css
font-family: 'Inter', 'Noto Sans Devanagari', system-ui, -apple-system, BlinkMacSystemFont, 'Segoe UI', sans-serif;
```
- **Devanagari Support**: `'Noto Sans Devanagari'` ensures Nepali customer names, business descriptions, and chat messages render with crisp metrics alongside Latin `'Inter'` glyphs.
- **Tabular Numerals**: Apply `tabular-nums` on stat counters, timestamps, prices (NPR), and table columns so numbers align cleanly.

### 3.2 Type Scale

| Token | Size | Line Height | Weight | Usage |
|---|---|---|---|---|
| `text-xs` | `12px` (`0.75rem`) | `16px` (`1.33`) | `400` / `500` | Helper text, timestamps, badges, table metadata |
| `text-sm` | `14px` (`0.875rem`) | `20px` (`1.43`) | `400` / `500` | Default app UI body, form labels (`font-medium`), table cells, nav links |
| `text-base` | `16px` (`1rem`) | `24px` (`1.50`) | `400` / `500` | Long-form reading, marketing body, auth lead copy |
| `text-lg` | `18px` (`1.125rem`) | `28px` (`1.55`) | `600` | Card section headings, modal titles, sub-headings |
| `text-xl` | `20px` (`1.25rem`) | `28px` (`1.40`) | `600` | Auth card title, secondary page headings |
| `text-2xl` | `24px` (`1.50rem`) | `32px` (`1.33`) | `600` / `700` | App `PageHeader` title, KPI metric values |
| `text-3xl` | `30px` (`1.875rem`) | `38px` (`1.27`) | `700` | Marketing hero headline (`30px` mobile, `36px–44px` on `lg:` landing only) |

### 3.3 Text Color & Weight Conventions
- **Headings**: `font-semibold` (`600`), `text-gray-900` (`--text-primary`), tight tracking (`-0.01em` on `text-xl`+).
- **Body Text**: `text-sm` or `text-base`, `font-normal` (`400`), `text-gray-700` (`--text-secondary`).
- **Form Labels**: `text-sm`, `font-medium` (`500`), `text-gray-700`.
- **Muted / Secondary Metadata**: `text-xs` or `text-sm`, `text-gray-500` (`--text-muted`).
- **Error Text**: `text-xs`, `font-medium`, `text-error-600`.

---

## 4. Spacing, Layout Grid & Radius

### 4.1 Spacing Scale (4px Base Unit)

| Token | Pixels | Common Application |
|---|---|---|
| `1` | `4px` | Icon-to-text tight gap, label-to-input gap (`4px–6px`) |
| `2` | `8px` | Inline button gap, compact badge padding, form helper spacing |
| `3` | `12px` | Compact card/button vertical padding, list item gap |
| `4` | `16px` | Standard component padding (`12px–16px`), mobile page margin, form field vertical rhythm |
| `5` | `20px` | Comfortable card padding on tablet/desktop |
| `6` | `24px` | Desktop page padding (`24px`), section gap (`24px–32px`), grid gutters |
| `8` | `32px` | Major section spacing (`32px`), desktop container margin (`24px–32px`) |
| `10` | `40px` | Auth card vertical padding, marketing subsection spacing |
| `12` | `48px` | Marketing section padding (mobile) |
| `16` | `64px` | Marketing section padding (desktop), top navbar height (`64px`) |

### 4.2 Border Radius
- **Inputs, Buttons, Dropdowns**: `6px` (`rounded-md`) or `8px` (`rounded-lg`)
- **Cards, Modals, Panels**: `12px` (`rounded-xl`)
- **Badges, Status Pills, Avatars**: `9999px` (`rounded-full`)

### 4.3 Z-Index Scale
- `z-10`: Sticky table headers / sub-bars
- `z-20`: Fixed sidebar / top header
- `z-30`: Dropdown menus, tooltips, popovers
- `z-40`: Drawers, slide-overs, mobile navigation sheet
- `z-50`: Modals, confirmation dialogs
- `z-[60]`: Toast notification stack

---

## 5. Component Library

All components live under `frontend/src/components/` organized by category (`ui`, `forms`, `feedback`, `data-display`, `navigation`, `layout`), written in strict TypeScript with full ARIA attributes, visible keyboard focus rings (`focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-accent-500 focus-visible:ring-offset-2`), and keyboard navigation.

### 5.1 Core UI & Actions (`components/ui/`)

| Component | Key Props / Variants | Accessibility & Behavior |
|---|---|---|
| **`Button`** | `variant`: `'primary' \| 'secondary' \| 'outline' \| 'ghost' \| 'danger'`<br>`size`: `'sm' (32px) \| 'md' (40px) \| 'lg' (44px)`<br>`loading?: boolean`, `disabled?: boolean`, `leftIcon?`, `rightIcon?`, `fullWidth?` | Renders `<button type="button">` by default. When `loading=true`, shows inline `Spinner`, preserves width to avoid layout shift, sets `aria-busy="true"` and `disabled`. |
| **`Card`** | `padding`: `'none' \| 'sm' (12px) \| 'md' (16px) \| 'lg' (24px)`<br>`variant`: `'default' \| 'elevated' \| 'interactive'`<br>Subcomponents: `CardHeader`, `CardTitle`, `CardDescription`, `CardContent`, `CardFooter` | Surface `#FFFFFF`, `1px solid gray-200`, `rounded-xl`. `interactive` adds hover border `gray-300` and `shadow-sm`. |
| **`Badge`** | `variant`: `'neutral' \| 'primary' \| 'success' \| 'warning' \| 'error' \| 'info'`<br>`size`: `'sm' \| 'md'` | Compact inline tag for roles, plans, platforms. Non-interactive unless paired with remove button (`aria-label="Remove <label>"`). |
| **`Avatar`** | `src?: string`, `name: string`, `size`: `'xs' (24px) \| 'sm' (32px) \| 'md' (40px) \| 'lg' (48px) \| 'xl' (64px)'`, `status?: 'online' \| 'offline' \| 'away'` | Displays image with `alt={name}`; gracefully falls back to deterministic initials on `primary-100` / `primary-800`. |
| **`StatusPill`** | `status`: `'active' \| 'pending' \| 'inactive' \| 'suspended' \| 'error' \| 'draft' \| 'scheduled' \| 'published' \| 'failed'`<br>`label?: string`, `showDot?: boolean` | Combines colored `6px` dot + concise status label (`text-xs font-medium`) so status never relies on color alone. |
| **`Tooltip`** | `content: ReactNode`, `side`: `'top' \| 'right' \| 'bottom' \| 'left'`, `delayMs?: number` | `role="tooltip"`, triggered on hover and keyboard focus (`aria-describedby`), dismissible with `Escape`. |

### 5.2 Form Controls (`components/forms/`)

| Component | Key Props / Variants | Accessibility & Behavior |
|---|---|---|
| **`FormField`** | `label: string`, `htmlFor: string`, `required?: boolean`, `error?: string`, `hint?: string`, `children` | Connects `<label>` via `htmlFor`, binds `aria-describedby` to hint/error IDs, sets `aria-invalid` on child control. |
| **`Input`** | `type`, `size`: `'sm' \| 'md' \| 'lg'`, `leftAddon?`, `rightAddon?`, `error?: boolean`, `disabled?: boolean` | Minimum height `40px` (`md`), `44px` on touch/mobile. Clear focus border (`accent-500`) or error border (`error-500`). Password inputs support show/hide toggle with `aria-label`. |
| **`Textarea`** | `rows?: number`, `maxLength?: number`, `showCount?: boolean`, `autoResize?: boolean`, `error?: boolean` | Optional character counter (`aria-live="polite"` near limit) for brand voice and social post captions. |
| **`Select`** | `options: SelectOption[]`, `value`, `onChange`, `placeholder?`, `searchable?: boolean`, `disabled?`, `error?` | Accessible listbox/combobox with `ArrowUp`/`ArrowDown`/`Enter`/`Escape` navigation and type-ahead. |
| **`Checkbox`** | `checked`, `indeterminate?: boolean`, `onChange`, `label`, `description?`, `disabled?` | Custom `16px×16px` box inside `44px` hit target on mobile; supports `aria-checked="mixed"` for indeterminate permission groups. |
| **`Switch`** | `checked`, `onChange`, `label`, `description?`, `size?: 'sm' \| 'md'`, `disabled?` | `role="switch"` with `aria-checked`. Used for business hours toggles, notification preferences, AI pause/resume. |
| **`RadioGroup`** | `name`, `options: RadioOption[]`, `value`, `onChange`, `orientation?: 'vertical' \| 'horizontal'` | `role="radiogroup"` with arrow-key cycling. Supports card-style radio options (e.g., Automation Mode, Plan Tier). |
| **`SearchInput`** | `value`, `onChange`, `onClear`, `placeholder?`, `debounceMs?: number`, `loading?: boolean` | Leading search icon, trailing clear (`X`) button when non-empty, `Escape` clears query. |
| **`DatePicker`** | `value`, `onChange`, `mode`: `'single' \| 'range' \| 'presets'`, `minDate?`, `maxDate?`, `presets?` | Keyboard-navigable calendar grid + quick presets (`Today`, `Last 7 days`, `Last 30 days`, `This month`) for Dashboard & Analytics. |

### 5.3 Overlays, Feedback & States (`components/feedback/`)

| Component | Key Props / Variants | Accessibility & Behavior |
|---|---|---|
| **`Modal`** | `open`, `onClose`, `title`, `description?`, `size`: `'sm' (400px) \| 'md' (520px) \| 'lg' (680px) \| 'xl' (840px)'`, `footer?` | `role="dialog" aria-modal="true"`. Traps focus, closes on `Escape` and backdrop click (unless `preventClose`), restores focus to trigger on close. |
| **`ConfirmationDialog`** | `open`, `onClose`, `onConfirm`, `title`, `description`, `confirmLabel`, `variant`: `'danger' \| 'warning' \| 'default'`, `requireTypedConfirmation?: string` | Built atop `Modal`. Supports typed verification (e.g., typing business name before deleting business). Confirm button shows loading spinner during async action. |
| **`Drawer`** | `open`, `onClose`, `side`: `'left' \| 'right'`, `title`, `size`: `'sm' \| 'md' \| 'lg'` | Slide-over panel for mobile navigation, team permission editing, or detail inspection. Focus-trapped with `Escape` close. |
| **`Toast`** | `variant`: `'success' \| 'error' \| 'warning' \| 'info'`, `title`, `description?`, `durationMs?: number`, `action?` | Fixed top-right (desktop) / top-center (mobile). Max 3 visible; `role="status"` (`aria-live="polite"`) for info/success, `role="alert"` for errors. |
| **`Spinner`** | `size`: `'xs' (14px) \| 'sm' (16px) \| 'md' (24px) \| 'lg' (36px)'`, `label?: string` | SVG ring with `aria-label` (defaults to `"Loading"`). |
| **`SkeletonLoader`** | `variant`: `'text' \| 'rect' \| 'circle' \| 'card' \| 'table-row'`, `count?: number` | Subtle pulse (`gray-200` → `gray-100`) matching final layout geometry to prevent CLS. Disabled animation under `prefers-reduced-motion`. |
| **`EmptyState`** | `icon`, `title`, `description`, `primaryAction?: { label, onClick \| href }`, `secondaryAction?`, `compact?: boolean` | Honest guidance when a list or module has zero records or is scheduled for a future milestone. |
| **`ErrorState`** | `title?`, `message`, `onRetry?`, `compact?: boolean` | Displays clear error summary + `Retry` button (`variant="outline"`). Supports inline card-level recovery without breaking the whole page. |

### 5.4 Data Display & Navigation (`components/data-display/`, `components/navigation/`, `components/layout/`)

| Component | Key Props / Variants | Accessibility & Behavior |
|---|---|---|
| **`Table`** | `columns`, `data`, `loading?`, `emptyState?`, `onRowClick?`, `sortState?`, `pagination?`, `mobileCardRender?` | Semantic `<table>` on `md+` with sticky header, sortable columns (`aria-sort`), and responsive card stack fallback on `<768px`. |
| **`DropdownMenu`** | `trigger`, `items: MenuItem[]`, `align`: `'left' \| 'right'` | `role="menu"`, `ArrowUp`/`ArrowDown` navigation, supports dividers, icons, and danger items. |
| **`Tabs`** | `tabs: TabItem[]`, `activeKey`, `onChange`, `variant`: `'underline' \| 'pills'`, `syncUrlParam?: string` | `role="tablist"` / `role="tab"` / `role="tabpanel"` with `ArrowLeft`/`ArrowRight` keyboard switching. |
| **`Breadcrumbs`** | `items: { label: string; href?: string }[]` | `<nav aria-label="Breadcrumb">` with `aria-current="page"` on the active trailing item. |
| **`PageHeader`** | `title`, `subtitle?`, `breadcrumbs?`, `actions?`, `meta?` | Consistent top bar for every app screen; stacks actions cleanly below title on mobile. |
| **`Stepper`** | `steps: { id, title, description?, status: 'completed' \| 'current' \| 'upcoming' }[]`, `orientation?: 'horizontal' \| 'vertical'` | Visualizes multi-step flows (Onboarding wizard, Social OAuth setup). Announces `"Step X of Y"` to screen readers. |

---

## 6. Layout Shells

### 6.1 Marketing Layout (`MarketingLayout`)
- **Used by**: Landing Page (`/`), legal/static marketing pages.
- **Structure**:
  - Sticky top header (`64px` height, `surface-primary/95 backdrop-blur`, `border-b border-gray-200`): SocialPilot AI logo (left), anchor nav links (`Features`, `How It Works`, `Pricing` — center/left), Auth CTAs (`Log in` ghost button + `Get Started` primary button — right). Mobile collapses nav into a slide-down menu or Drawer.
  - Full-width sections constrained to `max-w-7xl mx-auto px-4 sm:px-6 lg:px-8`.
  - Footer on `primary-950` (`#0A1628`) or `gray-50` with structured columns, language switcher (`English` / `नेपाली`), and copyright.

### 6.2 Auth Layout (`AuthLayout`)
- **Used by**: `/register`, `/login`, `/forgot-password`, `/reset-password`, `/verify-email`.
- **Structure**:
  - Full-viewport centered canvas on `surface-secondary` (`gray-50`), subtle top/bottom padding (`32px–48px`).
  - Brand lockup (SocialPilot AI logo + name) centered above a single `Card` (`max-w-[440px] w-full`, `p-6 sm:p-8`, `shadow-sm`).
  - Optional subtle footer below card (language switcher, Terms/Privacy links).
  - Redirects authenticated users automatically to `/dashboard` (or `/onboarding` if they have zero businesses).

### 6.3 App Layout (`AppLayout`)
- **Used by**: All authenticated workspace screens (`/dashboard`, `/team`, `/settings`, `/inbox`, etc.).
- **Structure**:
  - **Left Sidebar** (`240px` fixed on desktop `≥1024px`, `64px` icon-only rail on tablet `768px–1023px`, Drawer on mobile `<768px`):
    - Background: `primary-950` (`#0A1628`), text `gray-300`, active item `primary-800` (`#1E3A5F`) with `3px` left accent bar (`accent-500`) and white text.
    - Top: SocialPilot AI mark + workspace label.
    - Middle: Permission-filtered list of the 12 navigation items (scrollable if viewport height is short).
    - Bottom: Current plan pill (e.g., `Trial` / `Starter`) + compact user/help link.
  - **Top Header Bar** (`64px` height, `surface-primary`, `border-b border-gray-200`):
    - Left: Mobile hamburger trigger (`<768px`), **Business Switcher** dropdown (shows active business logo/initials, name, role badge; allows switching between businesses or `+ Create New Business`).
    - Right: Role badge, Quick Help/Status indicator, User Avatar dropdown (`Profile`, `Change Password`, `Log out`).
  - **Main Content Area**:
    - Background `surface-secondary` (`gray-50`).
    - Constrained content container (`max-w-7xl mx-auto p-4 md:p-6 lg:p-8`), except full-bleed screens like Unified Inbox (`/inbox`) which fill viewport height (`h-[calc(100vh-64px)]`).

---

## 7. Detailed Screen Specifications (Screens 1–5)

### Screen 1: Landing Page
- **URL**: `/`
- **Access**: Public (Authenticated users see `"Go to Dashboard"` in place of `"Get Started"` / `"Log in"` in the header, or can still browse `/` freely).
- **Layout**: `MarketingLayout`

#### Section Architecture
```text
+-------------------------------------------------------------------------+
| [Logo: SocialPilot AI]    Features   How It Works   Pricing   [Log in] [Get Started] |
+-------------------------------------------------------------------------+
| HERO                                                                    |
|  Headline: "Manage Your Social Media with AI"                           |
|  Subtext: Unified Facebook & Instagram inbox, AI-assisted customer      |
|  replies grounded in your business knowledge, and effortless publishing |
|  built for growing businesses.                                          |
|  [ Get Started -> ]   [ See How It Works ]                              |
|  (Clean UI preview graphic / structured illustration — no fake metrics) |
+-------------------------------------------------------------------------+
| FEATURES GRID (3 cols desktop, 2 cols tablet, 1 col mobile)             |
|  [Social Management]  [AI Replies]          [Content Creation]          |
|  [Analytics]          [Knowledge Base]      [Team Collaboration]        |
+-------------------------------------------------------------------------+
| HOW IT WORKS (Anchor #how-it-works — 3-step horizontal flow)            |
|  1. Connect Pages -> 2. Train Your AI -> 3. Reply & Publish Faster      |
+-------------------------------------------------------------------------+
| PRICING (Anchor #pricing — 3 cols desktop, stacked mobile)              |
|  [Starter]           [Growth (Popular)]     [Professional]              |
+-------------------------------------------------------------------------+
| FOOTER                                                                  |
|  Brand + Tagline | Product Links | Legal | Language Switcher (EN / NE)  |
+-------------------------------------------------------------------------+
```

#### Detailed Section Specs
1. **Top Navigation Header**:
   - Logo links to `/`.
   - Anchor links: `Features` (`#features`), `How It Works` (`#how-it-works`), `Pricing` (`#pricing`).
   - Right actions: `Log in` (`/login`) + `Get Started` (`/register`). On mobile (`<768px`), links collapse into a drawer triggered by a `44×44px` menu button.
2. **Hero Section**:
   - **Headline**: `"Manage Your Social Media with AI"` (`text-3xl sm:text-4xl lg:text-5xl font-bold text-gray-900 tracking-tight`).
   - **Subtext**: Concise 2-line explanation covering unified Facebook/Instagram messaging, knowledge-grounded AI replies, and content scheduling (`text-base sm:text-lg text-gray-600 max-w-2xl`).
   - **CTAs**:
     - Primary: `Get Started` (`Button variant="primary" size="lg"` → `/register`)
     - Secondary: `See How It Works` (`Button variant="outline" size="lg"` → smooth scroll to `#how-it-works`)
   - **Visual**: Clean, schematic product preview frame (Inbox + AI Draft card + Schedule snippet) styled with the exact `primary-950` sidebar and `surface-primary` tokens.
3. **Features Grid (`#features`)**:
   - Section title: `"Everything you need in one workspace"`.
   - 6 equal-height `Card` items (`3×2` grid on `lg:`, `2×3` on `md:`, `1×6` on mobile), each with a `40×40px` `primary-50` icon badge (`primary-600` icon), `text-lg font-semibold` title, and 2-line `text-sm text-gray-600` description:
     1. **Social Management**: Connect Facebook Pages and Instagram Professional accounts in one place.
     2. **AI Replies**: Draft or automate context-aware responses in English and Nepali with confidence controls.
     3. **Content Creation**: Generate captions, preview posts per platform, and schedule ahead on a visual calendar.
     4. **Analytics**: Track response times, AI resolution rates, conversation volume, and post engagement.
     5. **Knowledge Base**: Upload product catalogs, FAQs, and policies so AI answers accurately from your real business info.
     6. **Team Collaboration**: Invite staff with role-based permissions, assign conversations, and manage approvals.
4. **Pricing Section (`#pricing`)**:
   - Three plan cards (`Starter`, `Growth`, `Professional`) side-by-side on desktop:
     - **Starter**: For solo owners getting started — 1 workspace, limited social accounts & team seats, core inbox & scheduling. CTA: `Start Free Trial` → `/register?plan=starter`.
     - **Growth** (highlighted border `accent-500` + `"Most Popular"` badge): For growing teams — more staff seats, AI auto-replies, Knowledge Base RAG, lead pipeline. CTA: `Start Free Trial` → `/register?plan=growth`.
     - **Professional**: For multi-brand or high-volume businesses — multiple workspaces, higher AI & team limits, priority analytics. CTA: `Start Free Trial` → `/register?plan=professional`.
   - Note below cards: `"All plans include a free trial. Paid billing supports local Nepal payment providers (eSewa / Khalti) when activated."` (No fake Stripe/checkout claims.)
5. **Footer**:
   - Brand logo & short mission statement.
   - Navigation columns: Product (`Features`, `Pricing`, `Log in`, `Register`), Legal (`Privacy Policy`, `Terms of Service`).
   - **Language Switcher**: `Select` / segmented pill (`English` | `नेपाली`) that switches landing UI copy/locale preference (`localStorage`).
   - Copyright: `© {currentYear} SocialPilot AI. All rights reserved.`

#### States & Responsiveness
- **States**: Static marketing page; no blocking data fetches. Language toggle updates copy immediately.
- **Responsive**: Single-column vertical rhythm on `<768px`; header CTA buttons stay accessible; pricing cards stack in `Starter → Growth → Professional` order.

---

### Screen 2: Registration Page
- **URL**: `/register`
- **Access**: Public. If already authenticated, immediately redirect to `/dashboard` (or `/onboarding` if the user has no business yet).
- **Layout**: `AuthLayout`

#### Form Fields & Validation (Real-time Zod Schema)
| Field | Type & Attributes | Validation Rules | Error Message Example |
|---|---|---|---|
| **Full name** | `text`, `autoComplete="name"`, required | Trimmed length `2–100` chars | `"Please enter your full name (at least 2 characters)."` |
| **Email** | `email`, `autoComplete="email"`, required | Valid RFC email format, trimmed, lowercased on submit | `"Enter a valid email address."` |
| **Password** | `password` with show/hide toggle, `autoComplete="new-password"`, required | Min `8` chars, max `128`; recommend uppercase, lowercase, number/symbol | `"Password must be at least 8 characters."` |
| **Confirm password** | `password` with show/hide toggle, `autoComplete="new-password"`, required | Must strictly match `password` | `"Passwords do not match."` |
| **Accept terms** | `Checkbox`, required | Must be `true` | `"You must accept the Terms of Service and Privacy Policy."` |

#### Password Strength Indicator
- Rendered immediately below the `Password` input once the user starts typing:
  - 4-segment horizontal bar (`h-1.5 rounded-full`) + text label (`Weak`, `Fair`, `Good`, `Strong`) and checklist hints (`8+ characters`, `Uppercase & lowercase`, `Number or symbol`).
  - Colors: Weak (`error-500`), Fair (`warning-500`), Good (`info-500`), Strong (`success-500`).

#### Interaction & States
- **Validation Timing**: Validate on blur (`onBlur`) and re-validate on change (`onChange`) once a field has been touched or submitted.
- **Submit Button**: `"Create account"` (`Button variant="primary" fullWidth size="lg"`). Disabled only during active submission (`loading=true`), showing spinner + `"Creating account..."` so users always get validation feedback on click.
- **Success Flow**:
  1. `POST /api/v1/auth/register` succeeds (`201 Created`).
  2. Redirect to `/verify-email?email=<encoded_email>` (Email Verification Pending view within `AuthLayout`, showing instructions and a `"Resend verification email"` button with a 60s cooldown).
  3. Show `Toast` (`variant="success"`, `"Account created! Check your email to verify your address."`).
- **Error States**:
  - `409 Conflict` (Email already registered): Highlight `Email` field with inline error `"An account with this email already exists."` and inline link `"Sign in instead?"`.
  - `422 Validation Error`: Map backend field errors directly beneath respective inputs.
  - `5xx / Network Error`: Show dismissible `ErrorState` banner at the top of the card (`"We couldn't create your account right now. Please try again."`).
- **Footer Link**: `"Already have an account? Log in"` → `/login`.

---

### Screen 3: Login Page
- **URL**: `/login`
- **Access**: Public. If already authenticated, redirect to `/dashboard` (or `redirectTo` query param if safe internal path).
- **Layout**: `AuthLayout`

#### Form Fields
| Field | Type & Attributes | Validation Rules |
|---|---|---|
| **Email** | `email`, `autoComplete="email"`, required | Valid email format |
| **Password** | `password` with show/hide toggle, `autoComplete="current-password"`, required | Non-empty |
| **Remember me** | `Checkbox`, optional (default unchecked) | Controls refresh/session persistence preference |

#### Links & Actions
- Inline right-aligned above or beside `Remember me`: `"Forgot password?"` → `/forgot-password`.
- Primary button: `"Log in"` (`Button variant="primary" fullWidth size="lg"`).
- Below form: `"Don't have an account? Create one"` → `/register`.

#### Interaction, Security & States
- **Success Flow**:
  1. `POST /api/v1/auth/login` succeeds.
  2. Hydrate `AuthContext` with user profile & active business.
  3. Redirect to intended URL (`location.state.from` or `?next=`, validated as relative path) → otherwise `/dashboard` (or `/onboarding` if user belongs to 0 businesses).
- **Error States (Security-Hardened)**:
  1. **Invalid Credentials (`401`)**: Display a single alert banner above the form: `"Invalid email or password."` **Never reveal whether the email exists or which field is wrong.** Clear password or keep focus convenient without leaking info.
  2. **Email Not Verified (`403` `EMAIL_NOT_VERIFIED`)**: Display `warning` alert banner: `"Please verify your email address before signing in."` with an inline `"Resend verification email"` action button (triggers resend endpoint and shows confirmation toast).
  3. **Account Locked (`423` / `ACCOUNT_LOCKED`)**: Display `error` alert banner explaining the account is temporarily locked for security, with guidance to wait or reset password via `/forgot-password`.
  4. **Rate Limited (`429`)**: After 5 failed login attempts, display a `warning` banner with a **live countdown cooldown timer** (e.g., `"Too many login attempts. Please wait 04:59 before trying again."`). Disable the `Log in` button during cooldown and re-enable automatically when timer hits `00:00`.
  5. **Server / Network Error**: Generic retryable banner `"Unable to connect. Please check your internet connection and try again."`

---

### Screen 4: Forgot Password & Reset Password Pages
- **URLs**: `/forgot-password` and `/reset-password?token=<token>`
- **Access**: Public (Authenticated users may use `/settings` Change Password instead, or access `/forgot-password` if logged out).
- **Layout**: `AuthLayout`

#### Flow & States
```text
[1. /forgot-password] Enter Email -> Submit
        |
        v (Always show neutral confirmation)
[2. Request Sent View]
   "If an account exists with this email, you'll receive a password reset link."
   [ Back to Log in ]  |  [ Try another email ]
        |
        v (User clicks link in email)
[3. /reset-password?token=xxx]
   New Password (with strength indicator) + Confirm Password -> Submit
        |
        +--> Valid Token -> Redirect to /login + Success Toast
        +--> Invalid / Expired Token -> Error State + [ Request new reset link ]
```

1. **Step 1 — Request Reset (`/forgot-password`)**:
   - Heading: `"Reset your password"`, subtext: `"Enter the email address associated with your account and we'll send you a reset link."`
   - Field: `Email` (required, Zod email format validation).
   - Submit: `"Send reset link"` (`Button variant="primary" fullWidth`).
   - Back link: `"Back to log in"` → `/login`.
2. **Step 2 — Neutral Confirmation State**:
   - Regardless of whether the email exists in the database (to prevent account enumeration), transition the card to a confirmation state:
     - Success/Info icon + `"Check your inbox"`
     - Exact copy: `"If an account exists with this email, you'll receive a password reset link."`
     - Note for development/console backend if applicable is handled server-side; UI remains clean and honest.
     - Actions: `"Back to log in"` (`/login`) and `"Didn't receive it? Try again"` (resets form).
   - Rate limiting (`429`): Show cooldown timer banner if user requests too frequently.
3. **Step 3 — Reset Password (`/reset-password?token=xxx`)**:
   - On mount: If `token` query param is missing, immediately render invalid-link `ErrorState` with `"Request a new reset link"` → `/forgot-password`.
   - Fields:
     - `New password` (min 8 chars, strength indicator, show/hide toggle)
     - `Confirm new password` (must match)
   - Submit: `"Update password"` (`Button variant="primary" fullWidth`, loading state).
   - **Success**: Redirect to `/login` with `Toast` (`variant="success"`, `"Your password has been reset. You can now log in."`).
   - **Expired / Invalid / Used Token Error**: Replace form with clear `ErrorState` (`"This reset link has expired or has already been used."`) and primary button `"Request a new link"` → `/forgot-password`.

---

### Screen 5: Dashboard / Overview
- **URL**: `/dashboard`
- **Access**: Authenticated + has at least one active business (if user has 0 businesses, redirect to `/onboarding`).
- **Layout**: `AppLayout`

#### Page Wireframe
```text
+-------------------------------------------------------------------------+
| PageHeader: "Overview"   [Active Business Name]   [DateRange: Last 7d v]|
+-------------------------------------------------------------------------+
| STATS ROW (4 cols desktop, 2 cols tablet, 1 col mobile)                 |
| [Messages Today: 0] [Open Convos: 0] [Pending Approvals: 0] [AI Handled]|
|  Sub: "No data yet"   Sub: "No data yet"   Sub: "..."       Sub: "..."  |
+-------------------------------------------------------------------------+
| TWO-COLUMN MAIN GRID (7/12 left, 5/12 right on lg:)                     |
| +-----------------------------------+ +-------------------------------+ |
| | Recent Conversations              | | Upcoming Scheduled Posts      | |
| | (Latest 5 or honest EmptyState)   | | (Next 5 or honest EmptyState) | |
| +-----------------------------------+ +-------------------------------+ |
+-------------------------------------------------------------------------+
| QUICK ACTIONS ROW (4 cards)                                             |
| [Connect Account]   [Create Post]   [View Inbox]   [Manage Knowledge]   |
+-------------------------------------------------------------------------+
```

#### Sections & Honest Data Rules
1. **Page Header**:
   - Title: `"Overview"`
   - Subtitle / Context Pill: Active business name (e.g., `"Himalayan Roast Cafe"`).
   - Right Control: `DatePicker` preset selector (`Today`, `Last 7 days`, `Last 30 days`) affecting aggregate stat trends.
2. **Stats Cards Row** (4 equal cards):
   - **Messages Today**: Integer count (`tabular-nums`). Trend indicator (`+12% vs previous period`) only shown when prior-period data > 0; otherwise shows `0` with subtitle `"No data yet"`.
   - **Open Conversations**: Integer count of currently open threads. Subtitle `"No data yet"` when zero.
   - **Pending Approvals**: Count of content posts awaiting approval (or AI drafts pending review). Subtitle `"No data yet"` when zero.
   - **AI Handled**: Percentage or count of conversations handled by AI. Subtitle `"No data yet"` when zero.
   - *Rule*: Never render fake percentages or mock charts.
3. **Recent Conversations Card**:
   - Displays latest 5 conversations: Customer `Avatar`, customer name, platform icon (`Facebook` or `Instagram`), 1-line message preview (truncated), relative timestamp (`"5m ago"`), and `StatusPill`. Clicking a row navigates to `/inbox?conversation=<id>`.
   - **Empty State**: `EmptyState` inside card: `"No conversations yet. Connect a social account to get started."` with CTA button `"Connect Social Account"` → `/social-accounts` (shown if user has permission; otherwise omits unavailable action).
4. **Upcoming Scheduled Posts Card**:
   - Displays next 5 scheduled posts: thumbnail (or text-only indicator), caption snippet, platform badges, scheduled date/time in business timezone. Clicking navigates to `/calendar` or `/content`.
   - **Empty State**: `EmptyState` inside card: `"No scheduled posts. Create content in Content Studio."` with CTA button `"Open Content Studio"` → `/content`.
5. **Quick Actions Row** (4 clickable cards, permission-filtered):
   - **Connect Account** → `/social-accounts` (requires social account permission or links cleanly)
   - **Create Post** → `/content`
   - **View Inbox** → `/inbox`
   - **Manage Knowledge Base** → `/knowledge`
   - *Note*: Quick action cards whose underlying module is in a later milestone still navigate to that route, where the honest `"Coming in a later milestone"` empty state is shown (or hide cards the user's RBAC role cannot access).

#### States
- **Loading**: `SkeletonLoader` per section (4 stat card skeletons, 5 list-row skeletons in Recent Conversations and Scheduled Posts) so sections load independently without blocking the whole shell.
- **Empty (New Business)**: Top dismissible or persistent onboarding checklist banner if 0 social accounts are connected (`"Finish setting up your workspace: Connect a Facebook Page or Instagram account to start receiving messages."` + `"Connect Account"` CTA), plus `0` / `"No data yet"` stat cards and honest empty states in lists.
- **Error (Per-Section Isolation)**: If `/api/v1/dashboard/stats` or `/conversations` fails independently, only that card displays `ErrorState` with a `Retry` button; healthy sections continue rendering.
- **Data**: Populated cards with real counts, timestamps, and interactive rows.

---

## 8. Detailed Part 1 Workspace Screens (Screens 16, 17, 19)

> Although numbered 16, 17, and 19 in the overall route inventory, these three screens belong to **Part 1 (Milestones 1–2)** and are specified in full detail here for immediate implementation.

### Screen 16: Team Management (Detailed — Part 1)
- **URL**: `/team`
- **Access**: Authenticated + active business + requires `team.view` permission (redirect to `/dashboard` with toast `"You don't have permission to view Team Management"` if unauthorized).
- **Layout**: `AppLayout`

#### Sections
1. **Page Header**:
   - Title: `"Team Management"`
   - Subtitle: Seat usage counter from subscription entitlement (e.g., `"3 of 5 staff seats used"`).
   - Primary Action (rendered **only** if user has `team.manage`): `"Invite Member"` (`Button variant="primary"`). Disabled with tooltip if plan `max_staff` limit is reached, accompanied by an upgrade prompt link (`/billing`).
2. **Members Table** (`Table` on desktop, stacked member cards on `<768px`):
   - Columns:
     - **Member**: `Avatar` + Full Name + Email (`text-xs text-gray-500`) + `"You"` badge on current user.
     - **Role**: `Badge` (`Owner`, `Admin`, `Manager`, `Agent`, `Custom`).
     - **Status**: `StatusPill` (`Active`, `Invited` / `Pending`, `Suspended`).
     - **Permissions**: Concise summary (e.g., `"Full access"` or `"5 permissions"` with `Tooltip` listing scopes).
     - **Joined**: Formatted date (or `"Invited 2d ago"` for pending invites).
     - **Actions** (only if `team.manage` and target is not sole Owner): `DropdownMenu` (`Edit Role & Permissions`, `Resend Invite` if pending, `Suspend / Reactivate`, `Remove Member`).
3. **Invite Member Modal** (`Modal size="md"`):
   - **Email**: Required, validated email input.
   - **Role**: `Select` (`Admin`, `Manager`, `Agent` — Owner cannot be assigned via invite).
   - **Customize Permissions** (collapsible accordion / toggle): Pre-populated checkboxes based on selected role; allows granular override per permission group (`Inbox`, `Content`, `AI & Knowledge`, `CRM`, `Team & Settings`).
   - **Footer**: `Cancel` + `Send Invitation` (loading spinner; shows seat check error if limit reached).
4. **Role & Permission Editor** (`Drawer side="right" size="md"` or `Modal`):
   - Shows member identity header (non-editable name/email).
   - `Role` dropdown (changing role updates preset checkboxes with a warning if custom overrides exist).
   - Grouped permission `Checkbox` list with `indeterminate` group headers.
   - Footer: `Cancel` + `Save Changes`.
5. **Remove Member Confirmation**:
   - `ConfirmationDialog` (`variant="danger"`): `"Remove <Name> from <Business>?"`, explains immediate access revocation.

#### States
- **Loading**: Table skeleton rows (5 rows).
- **Empty (No Staff Beyond Owner)**: Show owner row + inline `EmptyState` banner below (`"You're the only member here. Invite teammates to collaborate on messages and content."` + `"Invite Member"` CTA if `team.manage`).
- **Pending Invites**: Visibly marked with `StatusPill status="pending"` (`"Invite Pending"`), `Resend Invite` and `Revoke Invite` actions.
- **Error**: Full-table `ErrorState` with `Retry` on fetch failure; inline validation/toast on invite/update failure.

---

### Screen 17: Business Settings (Detailed — Part 1)
- **URL**: `/settings`
- **Access**: Authenticated + active business + requires `business.view` (all form fields are read-only / Save hidden unless user also has `business.edit`; Danger Zone delete button requires Owner role / `business.delete`).
- **Layout**: `AppLayout`

#### Structure
- **Page Header**: `"Business Settings"` + active business name.
- **Tabs** (`Tabs variant="underline"` synced with `?tab=general|hours|notifications|danger`):
  1. **General Tab**:
     - **Logo Upload**: Square `80×80px` preview + `"Upload logo"` (`PNG/JPG/WebP, max 2MB`) and `"Remove"` button.
     - **Business Name** (`required`, 2–120 chars).
     - **Description** (`Textarea`, max 500 chars with counter — used as context for AI).
     - **Category** (`Select`, populated from configurable backend category list, e.g., Retail, Restaurant & Cafe, E-commerce, Healthcare, Education, Services, Other).
     - **Contact Info Grid** (2 cols): Contact Email, Phone Number (Nepal/international format hint), Website URL, Street/City Address.
     - **Regional Settings Grid** (2 cols):
       - **Timezone** (`Select`, defaults to `Asia/Kathmandu (UTC+05:45)`).
       - **Currency** (`Select`, defaults to `NPR (रू)` alongside `USD ($)`).
     - Sticky/bottom action bar: `"Save Changes"` (disabled until dirty; loading state; success toast).
  2. **Business Hours Tab**:
     - 7 rows (`Sunday` through `Saturday`, matching Nepal's workweek convention, or `Monday–Sunday` with `Sunday` clearly supported).
     - Each row: Day label | `Switch` (`Open` / `Closed`) | Opening Time picker (`09:00`) | Closing Time picker (`18:00`) | Quick action `"Copy to all open days"`.
     - Validation: Closing time must be after opening time.
     - Bottom action bar: `"Save Business Hours"`.
  3. **Notifications Tab**:
     - Toggle switches (`Switch` with description) for email notifications:
       - New inbound customer message (when unassigned)
       - Conversation assigned to you
       - Content post pending approval / published / failed
       - Team invitation accepted
       - Weekly summary digest
     - Honest note if email backend is in console/development mode when applicable.
     - Bottom action bar: `"Save Preferences"`.
  4. **Danger Zone Tab** (visible only to Owner / users with `business.delete`):
     - `Card` with `border-error-300 bg-error-50/30`:
       - Heading: `"Delete Business Workspace"`
       - Warning copy detailing soft-delete consequences: social disconnections, revoked staff access, hidden historical inbox & content data.
       - Button: `"Delete Business"` (`Button variant="danger"`).
       - Triggers `ConfirmationDialog` (`variant="danger"`, `requireTypedConfirmation={business.name}`): user must type the exact business name to enable the final `"Permanently Delete Business"` action.

#### States
- **Loading**: Form skeleton blocks per tab.
- **Read-Only View (`business.view` without `business.edit`)**: Subtle `info` banner `"You have view-only access to business settings."`; inputs disabled/read-only, Save buttons hidden.
- **Dirty Form Guard**: Warn or prompt before switching tabs/navigating away with unsaved changes.
- **Error**: Field-level validation errors + top `ErrorState` on load failure.

---

### Screen 19: Business Setup / Onboarding (Detailed — Part 1)
- **URL**: `/onboarding`
- **Access**: Authenticated. Automatically shown after first login/verification when user has 0 businesses, or reachable via `"+ Create New Business"` in the Business Switcher.
- **Layout**: Simplified focused shell (`AuthLayout`-inspired wide card `max-w-[680px]` with top logo + `"Log out"` / `"Back to Dashboard"` if user already has another business).

#### Stepper Flow (`Stepper` component at top)
```text
(1) Create Business  --->  (2) Business Info  --->  (3) Invite Team (Optional)  --->  (4) Done
```

1. **Step 1 — Create Business**:
   - Fields: `Business Name` (required), `Category` (searchable `Select` from configurable list, required).
   - Helper text: `"You can manage multiple businesses later depending on your plan."`
   - Action: `"Continue"` (validates and creates or drafts workspace; if plan `max_workspaces` limit reached when creating an extra business, show entitlement error with link to `/billing`).
2. **Step 2 — Business Info**:
   - Fields: `Description` (optional, helpful for AI), `Timezone` (default `Asia/Kathmandu`), `Currency` (default `NPR`), `Phone / Contact Email` (optional), `Logo` (optional).
   - Actions: `"Back"` + `"Save & Continue"`.
3. **Step 3 — Invite Team (Optional)**:
   - Inline multi-row invite builder: Email + Role (`Admin`, `Manager`, `Agent`) + `"+ Add another teammate"` (capped by trial `max_staff` entitlement).
   - Actions: `"Skip for now"` (secondary/ghost) | `"Send Invites & Continue"` (primary).
4. **Step 4 — Done**:
   - Success illustration/checkmark, summary of created business (name, category, trial plan activated, invites sent count).
   - Primary CTA: `"Go to Dashboard"` → `/dashboard`.
   - Secondary link: `"Configure Business Hours"` → `/settings?tab=hours`.

#### States
- **Loading**: Button spinner on step transitions.
- **Validation / Entitlement Error**: Inline field errors; entitlement limit banner if workspace creation exceeds subscription limit.

---

## 9. Outlined Screen Specifications (Parts 2–4)

> For modules not yet built in the active milestone, routes render an honest `"Coming in a later milestone"` `EmptyState` inside `AppLayout` (see Section 10.2).

### Screen 6: Unified Inbox (Outlined — Part 2)
- **URL**: `/inbox`
- **Access**: Authenticated + active business + `inbox.view_all` or `inbox.view_assigned`.
- **Layout**: Three-panel workspace inside `AppLayout` (`Conversation List 320px` | `Conversation Detail flex-1` | `Customer Info Sidebar 300px`).
- **Key Features**:
  - Platform filter (`All`, `Facebook`, `Instagram`), status filter (`Open`, `Pending`, `Closed`, `Escalated`), assignee filter (`All`, `Mine`, `Unassigned`).
  - Debounced `SearchInput` across customer names and message text.
  - Real-time message & status updates via SSE (with honest `"Reconnecting..."` indicator on disconnect).
  - Unread badge counts and 24-hour Meta messaging window warning indicator.
- **States**: Loading (3-panel skeleton), Empty (no social accounts connected vs. no matching conversations), Error (with retry), Conversations loaded, Conversation selected.

### Screen 7: Conversation Detail (Outlined — Part 2)
- **URL**: Nested inside `/inbox` (selected via `?conversation=<id>` or `/inbox/:id` on mobile).
- **Access**: Same as `/inbox`; replying requires `inbox.reply`; assigning requires `inbox.assign`.
- **Layout**: Center + Right panels of Unified Inbox (single screen with Back button on `<768px`).
- **Key Features**:
  - Chronological message thread with inbound/outbound/AI-sent attribution, delivery status, and attachments.
  - Reply composer (`Textarea`, attachment trigger, channel/24h window guard, template picker when >24h inactive).
  - AI suggestion cards (confidence score badge, `"Insert"`, `"Edit & Send"`, `"Dismiss"`).
  - Header conversation actions: Assign to staff, change status (`Open`, `Closed`, `Escalate`), view linked Customer/Lead in right sidebar.

### Screen 8: AI Settings (Outlined — Part 3)
- **URL**: `/settings/ai`
- **Access**: Authenticated + `ai.view` (`ai.manage` to edit).
- **Layout**: `AppLayout` single/two-column settings layout.
- **Key Features**:
  - Global **AI Pause / Resume** `Switch` in header with status pill.
  - **Automation Mode** `RadioGroup` (`Off`, `Suggest Only`, `Auto-Reply above threshold`).
  - **Confidence Threshold** slider (`0.50`–`0.95`) with clear explanation of fallback behavior.
  - **Brand Voice & Custom Instructions** editor (tone presets + Nepali/English language behavior + rules).
  - **Automation Rules** table/builder (trigger intent/keyword → action).
- **States**: Loading, Default/Unconfigured, Saved, Error.

### Screen 9: Social Accounts (Outlined — Part 2)
- **URL**: `/social-accounts`
- **Access**: Authenticated + `social.view` (`social.manage` to connect/disconnect).
- **Layout**: `AppLayout` grid layout.
- **Key Features**:
  - Connected accounts `Card` grid: Platform badge (Facebook Page / Instagram Professional), account name/handle, connection `StatusPill` (`Connected`, `Token Expiring`, `Error`), last synced timestamp, `Reconnect` / `Disconnect` actions.
  - Connect flow (`Modal` or inline flow): Platform selection → Instagram prerequisite note (must be Professional account linked to a Facebook Page) → OAuth redirect / mock OAuth flow when feature-flagged.
  - Disconnect `ConfirmationDialog` explaining impact on inbox & publishing.
- **States**: Loading, Empty (`"No social accounts connected"`), Connected list, OAuth pending/error.

### Screen 10: Content Studio (Outlined — Part 3)
- **URL**: `/content`
- **Access**: Authenticated + `content.view` (`content.create`, `content.approve`, `content.publish` for respective actions).
- **Layout**: `AppLayout` split composer (`Editor` left | `Live Platform Preview` right on desktop; tabbed on mobile).
- **Key Features**:
  - Platform targeting checkboxes (`Facebook Page`, `Instagram`).
  - Caption editor + **AI Generate / Rewrite** drawer (topic, tone, English/Nepali toggle).
  - Media upload dropzone with image/video preview and validation.
  - Status & approval workflow (`Save Draft`, `Submit for Approval`, `Approve` / `Request Changes`, `Schedule`, `Publish Now`).
  - Post list/tabs (`Drafts`, `Pending Approval`, `Scheduled`, `Published`, `Failed`).

### Screen 11: Content Calendar (Outlined — Part 3)
- **URL**: `/calendar`
- **Access**: Authenticated + `content.view`.
- **Layout**: `AppLayout` full-width calendar canvas.
- **Key Features**:
  - View switcher: `Month`, `Week`, `Day` (`Tabs`).
  - Platform and status filters.
  - Color-coded post chips (`Draft` gray, `Pending` amber, `Scheduled` blue, `Published` green, `Failed` red).
  - Drag-to-reschedule on desktop (`content.create` / `content.edit`); date-cell `"+ Create Post"` shortcut into Content Studio pre-filled with chosen date/time.
  - Day overflow popover and mobile agenda list view.

### Screen 12: Customers (Outlined — Part 4)
- **URL**: `/customers` (and `/customers/:id` or detail drawer)
- **Access**: Authenticated + `crm.view` (`crm.edit` for notes/contact updates).
- **Layout**: `AppLayout` with sub-navigation tab to `/leads`.
- **Key Features**:
  - Searchable, filterable customer `Table` (auto-created from inbound messages or manually added): Name, Platform handle(s), Phone/Email, Last Interaction, Total Conversations, Lead Status.
  - Customer Detail panel: Profile contact fields, linked social profiles, chronological conversation history, internal staff notes.
- **States**: Loading, Empty, Populated list, Detail open, Error.

### Screen 13: Leads (Outlined — Part 4)
- **URL**: `/leads`
- **Access**: Authenticated + `crm.view` (`crm.edit` to move stages/assign).
- **Layout**: `AppLayout` with sub-navigation tab to `/customers`, Kanban board (horizontal scroll on desktop, stage-tabbed list on mobile).
- **Key Features**:
  - 6 Kanban columns: `New` → `Interested` → `Contacted` → `Negotiating` → `Converted` / `Lost`.
  - Lead cards: Customer name, source platform, AI-suggested lead score badge, estimated value (NPR), assigned staff `Avatar`, last activity.
  - Drag-and-drop or dropdown stage change, Lead detail drawer with conversation link and notes.

### Screen 14: Analytics (Outlined — Part 4)
- **URL**: `/analytics`
- **Access**: Authenticated + `analytics.view`.
- **Layout**: `AppLayout` responsive grid.
- **Key Features**:
  - Header controls: `DatePicker` range selector + Platform filter + Export CSV (when supported).
  - Metric groups: Overview KPIs, Conversation Volume & Status Breakdown, AI Performance (auto-reply rate, acceptance rate, avg confidence), Content Engagement, Median First-Response Time.
  - Honest empty states per chart when selected range has zero events.

### Screen 15: Knowledge Base (Outlined — Part 3)
- **URL**: `/knowledge`
- **Access**: Authenticated + `knowledge.view` (`knowledge.manage` to upload/delete).
- **Layout**: `AppLayout`
- **Key Features**:
  - Document `Table` / list: Title, File Type (`PDF`, `TXT`, `DOCX`, `FAQ`), Chunk count, Processing `StatusPill` (`Pending`, `Processing`, `Ready`, `Failed`), Updated date, Actions (`Preview chunks`, `Reprocess`, `Delete`).
  - Upload flow (`Modal` with file dropzone + manual Q&A / text entry option).
  - Semantic search bar (`"Test knowledge retrieval"`) showing matched chunks and similarity scores.

### Screen 18: Billing & Subscription (Outlined — Part 4)
- **URL**: `/billing`
- **Access**: Authenticated + `billing.view` (`billing.manage` for plan changes).
- **Layout**: `AppLayout`
- **Key Features**:
  - **Current Plan Card**: Plan name (`Trial`, `Starter`, `Growth`, `Professional`), status badge, renewal/trial end date.
  - **Usage Meters**: Progress bars for Staff Seats, Workspaces, Connected Accounts, AI Replies / Knowledge Storage against plan limits.
  - **Plan Comparison**: Upgrade/downgrade cards. When payment provider is not configured, checkout honestly reports `"Payment provider not configured"` (never simulates payment success); when configured, routes through adapter (`eSewa`, `Khalti`, etc.).
  - **Payment History Table**: Invoice date, amount (NPR), provider, status, receipt link.

### Screen 20: Platform Administration (Outlined — Part 4)
- **URL**: `/admin`
- **Access**: Platform Super-Admin only (hidden from standard sidebar; guarded by platform-admin claim, redirects unauthorized users to `/dashboard`).
- **Layout**: Dedicated admin `AppLayout` variant with clear `"Platform Admin"` banner.
- **Key Features**:
  - System health metrics (API, Postgres/pgvector, Redis, Celery worker queue status).
  - User directory (search, lock/unlock, verification status).
  - Business workspace directory (plan overrides, soft-delete inspection).
  - Subscription overview & recent error/audit log viewer.

---

## 10. Navigation Structure & Access Control

### 10.1 Sidebar Items (12 Total)

| # | Label | Route | Icon (Lucide) | Required Permission | Milestone / Status |
|---|---|---|---|---|---|
| 1 | **Overview** | `/dashboard` | `LayoutDashboard` | Authenticated + Business | Part 1 |
| 2 | **Unified Inbox** | `/inbox` | `Inbox` | `inbox.view_all` or `inbox.view_assigned` | Part 2 |
| 3 | **AI Assistant** | `/settings/ai` | `Sparkles` | `ai.view` | Part 3 |
| 4 | **Social Accounts** | `/social-accounts` | `Share2` | `social.view` | Part 2 |
| 5 | **Content Studio** | `/content` | `PenSquare` | `content.view` | Part 3 |
| 6 | **Content Calendar** | `/calendar` | `CalendarDays` | `content.view` | Part 3 |
| 7 | **Customers & Leads** | `/customers` (sub-nav → `/leads`) | `Users` | `crm.view` | Part 4 |
| 8 | **Analytics** | `/analytics` | `BarChart3` | `analytics.view` | Part 4 |
| 9 | **Knowledge Base** | `/knowledge` | `BookOpen` | `knowledge.view` | Part 3 |
| 10 | **Team Management** | `/team` | `UserCog` | `team.view` | Part 1 |
| 11 | **Settings** | `/settings` | `Settings` | `business.view` | Part 1 |
| 12 | **Billing & Subscription** | `/billing` | `CreditCard` | `billing.view` | Part 4 |

> **Sub-navigation**: Clicking **Customers & Leads** opens `/customers`; a top `Tabs` bar inside both `/customers` and `/leads` toggles seamlessly between **Customers** (`/customers`) and **Leads Pipeline** (`/leads`).

### 10.2 Role-Based Visibility, Route Guards & Milestone Placeholders

1. **Permission-Hidden Navigation**:
   - Sidebar items the current user's role cannot access are **completely hidden** (never rendered as greyed-out/disabled links).
   - Evaluated via `usePermission()` against the active business's effective permissions.
2. **Route Guards**:
   - Unauthenticated users hitting any app route are redirected to `/login?next=<encoded_path>`.
   - Authenticated users with zero businesses are redirected to `/onboarding`.
   - Authenticated users navigating directly via URL to a route their role lacks permission for are redirected immediately to `/dashboard` with a `Toast` (`variant="warning"`, `"You don't have permission to access that page."`).
3. **Unbuilt Milestone Placeholder State**:
   - Routes belonging to modules not yet implemented in the current milestone (and accessible to the user's role) render `AppLayout` with `PageHeader` and a centered `EmptyState`:
     - Icon: `Clock` / `Layers`
     - Title: `"Coming in a later milestone"`
     - Description: Brief 1-line summary of what this module will provide and which milestone introduces it (e.g., `"Unified Inbox arrives in Milestone 3 (Part 2)."`).
     - Action: `"Back to Overview"` → `/dashboard`.

---

## 11. Responsive Behavior

| Breakpoint | Width | Sidebar & Navigation | Panel & Grid Behavior | Touch & Density |
|---|---|---|---|---|
| **Desktop** | `≥1024px` (`lg:`) | Full `240px` dark navy sidebar (`primary-950`) with icons + labels | Multi-panel layouts active (e.g., 3-panel Inbox, 4-col Dashboard stats, 2-col Settings/Content Studio, data `Table`s) | `24px–32px` page padding; compact `40px` inputs |
| **Tablet** | `768px–1023px` (`md:`) | Collapsed `64px` icon-only sidebar rail with `Tooltip` labels on hover/focus | 2-col stats grid; 3-panel layouts stack or collapse right sidebar into a `Drawer`; tables scroll horizontally or condense secondary columns | `24px` page padding; `40px–44px` interactive controls |
| **Mobile** | `<768px` (default) | Hamburger button in top bar opens full left `Drawer` (and optional fixed bottom bar for top 4 actions: `Overview`, `Inbox`, `Content`, `More`) | Single-panel views (Inbox shows list OR thread with Back button; tables switch to stacked `Card` rows; modals become full-width or bottom sheets) | `16px` page margins; minimum `44×44px` tap targets; sticky primary action bars where helpful |

---

## 12. Accessibility & Localization Checklist

- **Contrast**: All text meets WCAG 2.1 AA (`≥4.5:1` normal text, `≥3:1` large text and UI boundaries). White/gray-100 text on `primary-950` (`#0A1628`) exceeds `14:1`.
- **Keyboard Navigation**: Every button, link, tab, dropdown, modal, drawer, and date cell is operable via `Tab`, `Shift+Tab`, `Enter`, `Space`, `Escape`, and arrow keys without focus traps (except intentional modal/drawer traps).
- **Screen Readers**: Live regions (`aria-live="polite"` / `role="alert"`) announce form submission errors, toast notifications, cooldown timers, and SSE connection changes.
- **Language & Script Readiness**: UI strings externalized for `en` and `ne` (Nepali). Forms and message threads handle UTF-8 Devanagari text, mixed Nepali-English ("Nepali-English code-mixed") content, and `Asia/Kathmandu` timezone formatting (`+05:45`) without truncation bugs.
