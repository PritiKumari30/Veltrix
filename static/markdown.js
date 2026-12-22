/* Safe, dependency-free Markdown subset for model replies. Never renders raw HTML. */
"use strict";
(function(){
  const node=(tag,cls,text)=>{const n=document.createElement(tag);if(cls)n.className=cls;if(text!==undefined)n.textContent=text;return n;};
  const plain=(parent,text)=>parent.append(document.createTextNode(text));
  function inline(parent,text,depth=0){
    if(depth>5){plain(parent,text);return;}
    const tokens=/(`+`?[^\n`]+`+|\*\*[^*\n]+\*\*|__[^_\n]+__|~~[^~\n]+~~|\*[^*\n]+\*|\[[^\]\n]+\]\(https?:\/\/[^\s)]+\))/g;
    let pos=0;
    for(const match of text.matchAll(tokens)){
      plain(parent,text.slice(pos,match.index));
      const t=match[0];let el,content;
      if(t.startsWith("`")){el=node("code","inline-code",t.replace(/^`+|`+$/g,""));}
      else if(t.startsWith("**")||t.startsWith("__")){el=node("strong");content=t.slice(2,-2);}
      else if(t.startsWith("~~")){el=node("del");content=t.slice(2,-2);}
      else if(t.startsWith("*")){el=node("em");content=t.slice(1,-1);}
      else{
        const link=t.match(/^\[([^\]]+)\]\((https?:\/\/[^\s)]+)\)$/);
        if(link){
          try{const u=new URL(link[2]);if(!["https:","http:"].includes(u.protocol))throw Error();el=node("a","md-link",link[1]);el.href=u.href;el.target="_blank";el.rel="noopener noreferrer";}
          catch{plain(parent,t);}
        }
      }
      if(el){if(content!==undefined)inline(el,content,depth+1);parent.append(el);}
      pos=match.index+t.length;
    }
    plain(parent,text.slice(pos));
  }
  function codeBlock(language,code){
    const wrapper=node("div","code-block");
    const bar=node("div","code-bar");
    bar.append(node("span","code-language",language||"text"));
    const copy=node("button","code-copy","Copy code");copy.type="button";
    copy.onclick=async()=>{try{await navigator.clipboard.writeText(code);copy.textContent="Copied!";setTimeout(()=>copy.textContent="Copy code",1600);}catch{copy.textContent="Select code to copy";}};
    bar.append(copy);
    const pre=node("pre");const codeEl=node("code");
    const pattern=/(\/\/[^\n]*|#[^\n]*|"(?:\\.|[^"\\])*"|'(?:\\.|[^'\\])*'|\b(?:def|class|return|if|else|elif|for|while|break|continue|import|from|const|let|var|function|async|await|int|float|double|void|char|bool|auto|using|namespace|include|public|private|static|new|try|catch|throw|true|false|null|None|True|False)\b|\b\d+(?:\.\d+)?\b)/g;
    let pos=0;
    for(const m of code.matchAll(pattern)){
      plain(codeEl,code.slice(pos,m.index));
      const t=m[0],cls=t.startsWith("//")||t.startsWith("#")?"tok-comment":t.startsWith('"')||t.startsWith("'")?"tok-string":/^\d/.test(t)?"tok-number":"tok-keyword";
      codeEl.append(node("span",cls,t));pos=m.index+t.length;
    }
    plain(codeEl,code.slice(pos));pre.append(codeEl);wrapper.append(bar,pre);return wrapper;
  }
  function cells(line){return line.trim().replace(/^\|/,"").replace(/\|$/,"").split("|").map(x=>x.trim());}
  function isTable(lines,i){return i+1<lines.length&&lines[i].includes("|")&&/^\s*\|?\s*:?-{3,}:?\s*(?:\|\s*:?-{3,}:?\s*)+\|?\s*$/.test(lines[i+1]);}
  function isSpecial(lines,i){
    const l=lines[i]||"";
    return !l.trim()||/^\s*```/.test(l)||/^#{1,6}\s/.test(l)||/^\s*(?:[-+*]|\d+[.)])\s+/.test(l)||/^>\s?/.test(l)||/^\s*(?:-{3,}|\*{3,})\s*$/.test(l)||isTable(lines,i);
  }
  function render(container,text){
    const lines=String(text).replace(/\r\n?/g,"\n").split("\n");let i=0;
    container.classList.add("markdown");
    while(i<lines.length){
      const l=lines[i];
      if(!l.trim()){i++;continue;}
      const fence=l.match(/^\s*```\s*([\w+#.\-]*)\s*$/);
      if(fence){
        i++;const parts=[];
        while(i<lines.length&&!/^\s*```\s*$/.test(lines[i]))parts.push(lines[i++]);
        if(i<lines.length)i++;
        container.append(codeBlock(fence[1],parts.join("\n")));continue;
      }
      const heading=l.match(/^(#{1,6})\s+(.+)$/);
      if(heading){const h=node("h"+Math.min(heading[1].length+1,6));inline(h,heading[2]);container.append(h);i++;continue;}
      if(/^\s*(?:-{3,}|\*{3,})\s*$/.test(l)){container.append(node("hr"));i++;continue;}
      if(isTable(lines,i)){
        const outer=node("div","md-table-wrap");const t=node("table"),head=node("thead"),tr=node("tr");
        const header=cells(l);for(const c of header){const th=node("th");inline(th,c);tr.append(th);}
        head.append(tr);t.append(head);i+=2;const body=node("tbody");
        while(i<lines.length&&lines[i].includes("|")&&lines[i].trim()){
          const row=node("tr"),data=cells(lines[i++]);for(let k=0;k<header.length;k++){const td=node("td");inline(td,data[k]||"");row.append(td);}body.append(row);
        }
        t.append(body);outer.append(t);container.append(outer);continue;
      }
      const bullet=l.match(/^\s*([-+*]|\d+[.)])\s+(.+)$/);
      if(bullet){
        const ordered=/^\d/.test(bullet[1]),list=node(ordered?"ol":"ul");
        if(ordered)list.start=parseInt(bullet[1],10);
        while(i<lines.length){
          const m=lines[i].match(/^\s*([-+*]|\d+[.)])\s+(.+)$/);
          if(!m||/^\d/.test(m[1])!==ordered)break;
          const li=node("li");inline(li,m[2]);list.append(li);i++;
        }
        container.append(list);continue;
      }
      if(/^>\s?/.test(l)){
        const q=node("blockquote");
        while(i<lines.length&&/^>\s?/.test(lines[i])){const p=node("p");inline(p,lines[i++].replace(/^>\s?/,""));q.append(p);}
        container.append(q);continue;
      }
      const p=node("p");inline(p,l);i++;
      while(i<lines.length&&!isSpecial(lines,i)){p.append(node("br"));inline(p,lines[i++]);}
      container.append(p);
    }
  }
  window.VeltrixMarkdown={render};
})();
