import { Table2 } from "lucide-react";
import { useId, type ReactNode } from "react";

export type Table = { headers: string[]; rows: (string | number)[][] };

type Props = { title: string; note?: ReactNode; table: Table; children: ReactNode };

/** A chart and the same figures as a table. The drawing is hidden from screen readers
 * and takes no focus; the table is its text alternative. */
export default function ChartCard({ title, note, table, children }: Props) {
  const id = useId();
  return (
    <section aria-labelledby={id} className="card min-w-0 space-y-3">
      <h2 id={id} className="font-semibold">
        {title}
      </h2>
      {note && <p className="text-sm text-muted">{note}</p>}
      <div aria-hidden="true">{children}</div>
      <DataTable caption={title} table={table} />
    </section>
  );
}

export function DataTable({ caption, table }: { caption: string; table: Table }) {
  return (
    <details className="text-sm">
      <summary className="link inline-flex items-center gap-1.5 py-1">
        <Table2 aria-hidden="true" className="size-4" />
        View data table
      </summary>
      <div role="region" aria-label={`${caption}: data`} tabIndex={0} className="mt-2 overflow-x-auto">
        <table className="w-full border-collapse text-left tabular-nums">
          <caption className="sr-only">{caption}</caption>
          <thead>
            <tr>
              {table.headers.map((header) => (
                <th key={header} scope="col" className="border-b border-field px-2 py-1 font-semibold">
                  {header}
                </th>
              ))}
            </tr>
          </thead>
          <tbody>
            {table.rows.map((row) => (
              <tr key={row[0]}>
                {row.map((cell, column) =>
                  column === 0 ? (
                    <th key={column} scope="row" className="border-b border-line px-2 py-1 font-medium">
                      {cell}
                    </th>
                  ) : (
                    <td key={column} className="border-b border-line px-2 py-1">
                      {cell}
                    </td>
                  ),
                )}
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    </details>
  );
}
