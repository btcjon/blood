// Reads TypeScript and JavaScript into facts. Usage: parse.mjs <root> <list-of-files>
import { readFileSync } from "node:fs";
import ts from "./node_modules/typescript/lib/typescript.js";

const [root, list] = process.argv.slice(2);
const facts = [];
for (const file of readFileSync(list, "utf8").split("\n").filter(Boolean)) {
  const text = readFileSync(`${root}/${file}`, "utf8");
  const tree = ts.createSourceFile(file, text, ts.ScriptTarget.Latest, true);
  const add = (kind, name, node) =>
    facts.push({ kind, name, file, line: tree.getLineAndCharacterOfPosition(node.getStart(tree)).line + 1 });
  const visit = (node) => {
    if ((ts.isFunctionDeclaration(node) || ts.isClassDeclaration(node) || ts.isInterfaceDeclaration(node) ||
         ts.isTypeAliasDeclaration(node) || ts.isEnumDeclaration(node) || ts.isMethodDeclaration(node)) && node.name)
      add(ts.isFunctionDeclaration(node) || ts.isMethodDeclaration(node) ? "function" : "type", node.name.getText(tree), node);
    else if (ts.isVariableDeclaration(node) && node.initializer &&
             (ts.isArrowFunction(node.initializer) || ts.isFunctionExpression(node.initializer)))
      add("function", node.name.getText(tree), node);
    else if (ts.isImportDeclaration(node) && ts.isStringLiteral(node.moduleSpecifier))
      add("import", node.moduleSpecifier.text, node);
    if ((ts.isPropertyAccessExpression(node) || ts.isElementAccessExpression(node)) &&
        node.expression.getText(tree) === "process.env") {
      const name = ts.isPropertyAccessExpression(node) ? node.name.text
        : ts.isStringLiteral(node.argumentExpression) ? node.argumentExpression.text : "";
      if (name) add("env", name, node);
    }
    if (ts.isStringLiteralLike(node)) {
      const flag = node.text.match(/^(?:-\w, )?(--[a-z][a-z0-9-]+)(?:[ =<[]|$)/);
      if (flag) add("flag", flag[1], node);
      else if (/^https?:\/\/[^\s]+$/.test(node.text)) add("url", node.text, node);
    }
    ts.forEachChild(node, visit);
  };
  visit(tree);
}
process.stdout.write(JSON.stringify({ parser: `typescript ${ts.version}`, facts }));
