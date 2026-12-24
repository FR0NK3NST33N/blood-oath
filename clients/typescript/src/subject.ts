/** Standard Schema subset consumed by the OpenAuth-compatible client. */
export interface Schema<T = unknown> {
  readonly "~standard": {
    readonly validate: (input: unknown) => Result<T> | Promise<Result<T>>;
  };
}
type Result<T> = { value: T; issues?: undefined } | { issues: readonly unknown[] };
export type SubjectSchema = Record<string, Schema>;
export type Subject<S extends SubjectSchema> = {
  [K in keyof S]: { type: K; properties: S[K] extends Schema<infer T> ? T : never }
}[keyof S];

export function createSubjects<S extends SubjectSchema>(subjects: S): S {
  return { ...subjects };
}
