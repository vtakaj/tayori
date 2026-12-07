# セキュリティ情報の選び方

## 件数

重要度の高い順に、合計 10〜15 件程度に絞る。

## 優先するもの

- 悪用が確認された脆弱性（CISA KEV、「すでに悪用」「ゼロデイ」）
- CVSS が Critical / High の脆弱性
- JPCERT/CC、IPA の注意喚起
- Microsoft / Azure（MSRC）、AWS のセキュリティ情報
- Linux、Kubernetes、Web アプリ系の OSS（PHP、Laravel、GitLab、Tomcat など）、主要なブラウザと OS
- 日本国内の大きなインシデント

## 絞り方

- GitHub Advisory は件数が多い。広く使われているパッケージ（npm / PyPI / Maven / Go / Composer / NuGet の主要なライブラリやフレームワーク）の critical を中心に、2〜4 件にまとめる。マイナーなパッケージは省く
- 製品発表、単なる業界ニュース、PR 記事は載せない（Publickey や @IT の「PR：」で始まる記事、セキュリティと関係のない記事）

## 書き方

各項目は「何が・どの製品に・どう影響し・何をすべきか」を 1〜2 文で書く。

## 小見出し

    ### 🔴 要対応（悪用確認・Critical）
    ### 🟡 注目の脆弱性・アップデート
    ### 📰 インシデント・動向

## 報告

完了の報告には、🔴 の項目の見出しを書く。
