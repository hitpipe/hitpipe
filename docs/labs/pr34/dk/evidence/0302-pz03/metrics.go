// Metrics for the iam-contractcheck run function, using the Go 1.27.2 lexer and AST.
package main

import (
	"fmt"
	"go/ast"
	"go/parser"
	"go/scanner"
	"go/token"
	"math"
	"os"
)

func main() {
	if len(os.Args) < 2 {
		fmt.Fprintln(os.Stderr, "usage: go run metrics.go SOURCE.txt [SOURCE.txt ...]")
		os.Exit(2)
	}
	for _, path := range os.Args[1:] {
		if err := printMetrics(path); err != nil {
			fmt.Fprintln(os.Stderr, err)
			os.Exit(1)
		}
	}
}

func printMetrics(path string) error {
	data, err := os.ReadFile(path)
	if err != nil {
		return err
	}
	files := token.NewFileSet()
	parsed, err := parser.ParseFile(files, path, data, 0)
	if err != nil {
		return err
	}
	for _, decl := range parsed.Decls {
		fn, ok := decl.(*ast.FuncDecl)
		if !ok || fn.Recv != nil || fn.Name.Name != "run" || fn.Body == nil {
			continue
		}
		start, end := files.Position(fn.Body.Lbrace), files.Position(fn.Body.Rbrace)
		body := data[start.Offset+1 : end.Offset]
		n1, n2, N1, N2 := halstead(body)
		n, N := n1+n2, N1+N2
		volume := float64(N) * math.Log2(float64(n))
		difficulty := (float64(n1) / 2) * (float64(N2) / float64(n2))
		decisions, boolean := complexity(fn.Body)

		fmt.Printf("%s: run, lines %d–%d\n", path, start.Line, end.Line)
		fmt.Printf("n1=%d  n2=%d  N1=%d  N2=%d  n=%d  N=%d\n", n1, n2, N1, N2, n, N)
		fmt.Printf("V=%.3f  D=%.3f  E=%.3f  B=%.3f\n", volume, difficulty, volume*difficulty, volume/3000)
		fmt.Printf("Cyclomatic: 1 + %d decisions + %d short-circuit operators = %d\n",
			decisions, boolean, 1+decisions+boolean)
		return nil
	}
	return fmt.Errorf("%s: function run with a body was not found", path)
}

func halstead(body []byte) (n1, n2, N1, N2 int) {
	f := token.NewFileSet().AddFile("run body", -1, len(body))
	var s scanner.Scanner
	s.Init(f, body, nil, 0)
	operators, operands := make(map[token.Token]bool), make(map[string]bool)
	for {
		_, tok, lit := s.Scan()
		switch tok {
		case token.EOF:
			return len(operators), len(operands), N1, N2
		case token.LPAREN, token.RPAREN, token.LBRACK, token.RBRACK, token.LBRACE, token.RBRACE,
			token.COMMA, token.PERIOD, token.COLON, token.SEMICOLON:
			continue
		}
		if tok.IsLiteral() {
			operands[lit] = true
			N2++
		} else {
			operators[tok] = true
			N1++
		}
	}
}

func complexity(body *ast.BlockStmt) (decisions, boolean int) {
	ast.Inspect(body, func(node ast.Node) bool {
		switch node := node.(type) {
		case *ast.IfStmt, *ast.ForStmt, *ast.RangeStmt:
			decisions++
		case *ast.CaseClause:
			if len(node.List) > 0 {
				decisions++
			}
		case *ast.CommClause:
			if node.Comm != nil {
				decisions++
			}
		case *ast.BinaryExpr:
			if node.Op == token.LAND || node.Op == token.LOR {
				boolean++
			}
		}
		return true
	})
	return decisions, boolean
}
