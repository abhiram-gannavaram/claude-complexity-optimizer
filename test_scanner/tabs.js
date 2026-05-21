function tabbed(data) {
	for (let i = 0; i < data.length; i++) {
		for (let j = 0; j < data[i].length; j++) {
			data[i][j].sort();
		}
	}
}
