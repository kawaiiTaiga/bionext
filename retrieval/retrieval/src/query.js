const { search } = require("./retriever");

async function run() {
  const question = process.argv.slice(2).join(" ").trim();
  if (!question) {
    console.error("Usage: npm run query -- \"Your question\"");
    process.exit(1);
  }

  const result = await search({ query: question });
  console.log(JSON.stringify(result, null, 2));
}

if (require.main === module) {
  run().catch((err) => {
    console.error(err);
    process.exit(1);
  });
}
