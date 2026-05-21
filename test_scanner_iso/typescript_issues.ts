// Test case: TypeScript complexity issues

function findDuplicates(arr: number[], lookup: number[]): number[] {
    const dups: number[] = [];
    for (const a of arr) {
        for (const l of lookup) {
            if (lookup.indexOf(a) >= 0) {
                dups.push(a);
            }
        }
    }
    return dups;
}

class DataProcessor {
    process(items: any[][]) {
        for (const chunk of items) {
            chunk.sort((a, b) => a.value - b.value);
        }
    }
}

function TableComponent({ rows }: { rows: any[] }) {
    const sorted = rows.sort((a, b) => a.id - b.id);
    const filtered = sorted.filter(r => r.active);
    return filtered.map(r => <tr key={r.id}><td>{r.name}</td></tr>);
}
