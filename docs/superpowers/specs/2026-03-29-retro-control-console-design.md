# Retro Control Console Design

## Summary

This spec defines the UI redesign for the Social Assistant admin experience. The current frontend has two disconnected visual languages:

- `/console` uses a glassy, Apple-like interface.
- `/admin/settings` uses a simple static admin form layout.

The redesign unifies both screens under a single visual and structural system inspired by `DESIGN.md`: high-contrast retro-digitalism with heavy borders, zero-radius corners, stacked panels, and editorial control-room hierarchy.

The implementation will migrate the frontend to a React + Vite single-page app while keeping existing backend APIs and URLs compatible.

## Goals

- Unify `/console` and `/admin/settings` under one coherent UI system.
- Match the look-and-feel of `DESIGN.md` without making the product tiring to use.
- Upgrade the frontend from raw HTML pages to a React + Vite SPA.
- Preserve existing backend endpoints and core feature behavior.
- Improve layout clarity by reorganizing each screen into a control-console workflow.

## Non-Goals

- No backend API redesign.
- No workflow changes to approval, OCR, LLM, knowledge, or learning logic.
- No broad product-scope expansion beyond the current pages and capabilities.
- No attempt to preserve the current Apple-style visual direction.

## Chosen Product Direction

### Information Architecture

The approved layout direction is a split-column operator console rather than a folder-like workspace. The product should feel like a purpose-built review and configuration terminal, not a soft dashboard and not a literal file cabinet.

### Visual Tone

The approved styling direction is a balanced retro control console:

- Strong black borders and hard offsets remain.
- Corners stay square.
- Surfaces use warm paper-like neutrals.
- Accent pink is reserved for active, highlighted, or cautionary states.
- Spacing remains usable and breathable for repeated daily interactions.

This intentionally softens the harshest version of the retro style while preserving its identity.

## UX Principles

### 1. Border-First Visual Hierarchy

Primary hierarchy comes from border weight, panel nesting, and background changes, not shadows or rounded surfaces.

- Main containers use `3px` dark borders.
- Nested modules use `2px` dark borders.
- Internal separation uses background tone shifts instead of thin rules.

### 2. Stacked, Operational Layout

Each screen should read as an active workstation:

- Left: navigation or queue context
- Center: primary work surface
- Right: inspector, notes, actions, or contextual guidance

### 3. Consistent Shell

Both pages should share the same outer frame:

- top window/header bar
- left global navigation rail
- main content canvas
- right contextual utility rail where appropriate

### 4. High Legibility

The style should feel opinionated, but readability wins over aesthetic purity when the two conflict.

## Visual System

### Color Tokens

Base palette follows the design reference:

- App background: `#fcf9f2`
- Main surface: `#ffffff`
- Nested surface: `#ebe8e1`
- Accent surface: `#ffb8af`
- Primary text / border: `#1c1c18`

Supplementary tokens may be derived for status colors, but they must stay muted and fit the analog-archival palette.

### Shape and Depth

- All corners are `0px`.
- No soft material-style shadows.
- Floating emphasis uses hard-offset black backing, typically `3px` to `6px`.
- Motion should be short and snappy, around `100ms`, avoiding smooth floaty transitions.

### Typography

- Headlines: expressive grotesk style similar to Space Grotesk.
- Body/UI text: highly legible sans-serif.
- Labels and metadata: bold, uppercase, compact.

If loading custom fonts is feasible within the frontend build, use a display grotesk plus a clean UI sans pairing. If not, use a close fallback stack while keeping the same typographic hierarchy.

## App Architecture

### Frontend Stack

- React
- Vite
- SPA routing
- Shared component-based design system inside the app

### Backend Compatibility

FastAPI continues to expose:

- `/console`
- `/admin/settings`
- `/admin/llm`

These routes should return the frontend entry page, and the React router should resolve the correct screen. Existing JSON endpoints remain unchanged.

Built frontend assets should be emitted into a backend-served static directory inside the repository, and FastAPI should serve the compiled `index.html` plus hashed JS/CSS assets from that location. The exact implementation can vary, but the artifact location must be stable and checked into the integration path so local runs and production runs use the same serving model.

### Frontend Structure

Recommended structure:

- `AppShell`
- `ConsolePage`
- `SettingsPage`
- shared UI primitives
- feature-specific modules for approvals, settings forms, knowledge items, and reports

Core shared components:

- Window frame
- Section panel
- Form field
- Button variants
- Status badge
- Queue/list card
- Inspector block
- Empty state

## Page Designs

### Console Page

The console becomes a real split-column review workstation.

#### Left Column

- Queue filters
- review mode indicators
- compact status blocks
- pending item navigation

This column provides queue context and quick orientation.

#### Center Column

- pending approval stack or list
- current conversation / draft details
- OCR or extracted context where applicable

This is the primary review surface and should hold the most visual weight.

#### Right Column

- approve / reject / revise actions
- AI-assisted suggestions
- coach notes
- contextual metadata

Actions should no longer feel scattered across unrelated containers. This column serves as the operational action rail.

#### Console Styling Notes

- Selected item cards should visibly elevate using accent background or hard-shadow framing.
- Action controls should feel dense and decisive.
- Related decision support content should live close to the action zone.

### Settings Page

The settings experience becomes a configuration workstation instead of a long generic form page.

#### Left Column

- module navigation
- system overview
- configuration status summary

Suggested modules:

- Vision
- LLM
- Knowledge
- Learning

#### Center Column

- active module configuration panel
- primary editable fields
- grouped settings sections
- upload or testing interfaces

#### Right Column

- usage notes
- validation and test feedback
- recent configuration state
- quick guidance for the active section

This makes the page feel like part of the same console family as the review screen.

## Routing

The SPA should support at least:

- `/console`
- `/admin/settings`
- `/admin/llm`

`/admin/llm` may resolve to the settings page with the LLM section selected by default.

## Data Flow

The frontend should continue using the existing APIs directly. No API contract changes are required for this redesign.

Existing endpoints expected to remain in place include:

- `/settings/vision`
- `/settings/llm`
- `/settings/knowledge`
- `/settings/knowledge/upload`
- `/learning/report`
- existing approval and console-related endpoints already used by the current page

The migration should focus on adapting current fetch logic into React page- and feature-level state.

## Error Handling

- Failed loads should render inline status panels, not only alerts.
- Destructive actions should have clear visual confirmation states.
- Async states should use visible labels or banners in the same retro component language.
- Empty states should be deliberate panels, not missing content.

## Testing Strategy

Minimum verification for the redesign:

- App routes render the correct page shell.
- Settings page renders core sections and key form groups.
- Console page renders queue, detail, and action regions.
- Critical async states remain visible after migration.
- Production build succeeds and backend serves the frontend entry correctly.

Testing should focus on behavior and structure rather than brittle visual snapshots.

## Migration Strategy

### Phase 1

- Introduce Vite + React frontend structure.
- Add shared design tokens and shell layout.
- Route both pages through the SPA.

### Phase 2

- Rebuild settings page in React.
- Rebuild console page in React.
- Port existing fetch and interaction logic.

### Phase 3

- Verify backend route compatibility.
- Remove reliance on legacy raw HTML pages where safe.

## Risks

### Build Integration Risk

Serving a Vite-built SPA from FastAPI introduces an asset integration step. The implementation must clearly define where build artifacts live and how FastAPI returns them.

### Styling Drift Risk

The retro visual system is distinct enough that ad hoc per-page CSS will quickly drift. Shared tokens and primitives are required early.

### Migration Complexity Risk

The current console page has substantial inline logic. Porting it cleanly requires careful decomposition so UI cleanup does not break approval workflows.

## Open Decisions Already Resolved

- Both pages will be redesigned, not just the settings page.
- The frontend will be upgraded to React + Vite.
- The redesign may substantially reorganize layout and component structure.
- The overall shell will use the split-column operator console pattern.
- The final tone is the balanced retro control console variant.

## Acceptance Criteria

- `/console` and `/admin/settings` feel like parts of one product.
- The interface visibly reflects the retro high-contrast design direction.
- Existing backend endpoints continue to work without contract changes.
- The new UI is componentized and maintainable in React.
- The result improves readability and operator workflow over the current HTML pages.
