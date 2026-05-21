// False positive test cases in JS

function chainedArrayMethods(items) {
    const filtered = items.filter(x => x > 0);
    const mapped = filtered.map(x => x * 2);
    const reduced = mapped.reduce((a, b) => a + b, 0);
    return reduced;
}

function stringFindInLoop(texts) {
    for (const text of texts) {
        const idx = text.find("needle");
        console.log(idx);
    }
}

function arrayFindInLoop(items) {
    for (const item of items) {
        const found = item.find(x => x > 0);
        console.log(found);
    }
}
