// Test case: JavaScript complexity issues

function processData(data, targets) {
    const results = [];
    for (let i = 0; i < data.length; i++) {
        for (let j = 0; j < targets.length; j++) {
            if (targets.includes(data[i])) {
                results.push(data[i]);
            }
        }
    }
    return results;
}

function sortInLoop(items) {
    items.forEach(chunk => {
        chunk.sort();
    });
}

function queryInLoop(users) {
    users.forEach(user => {
        fetch(`/api/users/${user.id}`)
            .then(r => r.json());
    });
}

function Component({ items }) {
    const sorted = items.sort((a, b) => a - b);
    return sorted.map(x => <div>{x}</div>);
}
