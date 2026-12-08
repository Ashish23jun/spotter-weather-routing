/**
 * Typed API contract shared by the web app.
 * `schema.d.ts` is generated from the Django OpenAPI schema with `make client`;
 * CI fails if it is out of date.
 */
import type { components, paths } from './schema'

export type { components, paths }
export type Schemas = components['schemas']
