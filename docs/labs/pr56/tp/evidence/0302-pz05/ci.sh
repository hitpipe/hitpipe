export GH_NO_UPDATE_NOTIFIER=1
gh run view 49738941670 -R hitpipe/hitpipe --json url,workflowName,event,headSha,conclusion,jobs --jq '.url,.workflowName,.event,.headSha,.conclusion, (.jobs[] | [.name,.conclusion] | @tsv), (.jobs[]|select(.name=="Processing package Linux arm64")|.steps[]|[.name,.conclusion]|@tsv)'
