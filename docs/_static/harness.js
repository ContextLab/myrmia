/* Coordinates belong to the SVG viewBox. Each route can also be followed
   from the keyboard through the destination buttons in the inspector. */
(() => {
  const task = {
    height: 638,
    nodes: {
      goal: [220, 34, "Goal & limits", "start",
        "Describe the deliverable, how to check it and how much to spend. A model can draft a split for approval. Drafting uses a separate call outside the run.",
        "Our notes app has three weeks of reviews and support tickets. Which fix will help the most people? Require a ranked report within 18 calls and ten minutes."],
      plan: [220, 112, "Divide work?", "choice",
        "The caller can accept a draft, supply a nested plan or let one worker solve directly. Choose a split only when independent pieces justify the extra work.",
        "The demo supplies two classification tasks and one owner. Each analyst can label one channel independently. Both need the same twelve comments."],
      solo: [90, 196, "Direct task", "work",
        "One worker owns the whole result. It can still depend on a digest when the inputs are long. A direct solution avoids planning and integration calls.",
        "For a handful of clearly tagged issues, one Python worker could group the counts. Here the labels have to be inferred from the complaints."],
      team: [350, 196, "Task tree", "work",
        "Each child gets its own goal, workspace and check. A child can itself have children. Independent branches can run concurrently, even on one model.",
        "One worker classifies app reviews R1–R6. Another classifies tickets T1–T6. The owner will join their labels to user counts. Open a weekly file to see a raw complaint."],
      ready: [220, 280, "Dependencies", "work",
        "Run leaves first. Wait for children and any shared digest, then copy their accepted files into the parent workspace. A failed dependency blocks its consumers.",
        "Six readers extract records. Five mergers combine them into a shared digest. R2 appears in two overlapping sections of week 1. Its eight users enter the digest once."],
      budget: [220, 358, "Can it run?", "choice",
        "Check the deadline, context and worker availability. Use the pinned worker or the eligible worker with the best tier and cost. Reserve work and any model review together. Tool rounds cost extra.",
        "After eleven reading calls, seven remain. Budget two for classification and one for ranking. The spare four allow retries. Only the classifications need judgment."],
      stop: [76, 358, "Stop", "warn",
        "Exhausted limits, a halt, missing evidence or repeated worker errors can stop progress. Browser results with unresolved evidence need testing. Keep saved candidates separate from published results.",
        "If the ticket labels never pass, publishing a ranking from reviews alone would leave out half the groups. Inspect the rejected labels and continue with guidance."],
      work: [220, 436, "Run worker", "work",
        "A worker sees its goal, guidance and available inputs. Save a version and charge the attempt. Retry transient errors within a separate attempt limit. Ignore results that arrive after a halt.",
        "“My phone still shows yesterday’s notes” and “Changes on desktop never reach my phone” describe the same problem. The analysts return R1=sync and T2=sync."],
      check: [220, 514, "Pass check?", "choice",
        "Check the saved version by exact match, trusted command or model review. Eligible HTML results use browser evidence. Explicit plans may omit a check and accept an unverified output.",
        "Each channel has an answer key for all six labels. A missing ID, a duplicate or the wrong category fails the file comparison."],
      fix: [364, 514, "Repair", "warn",
        "A configured repair child can fix a failed handoff. Otherwise the worker retries with feedback. Reserve again and recheck. Finite runs default to two repairs. A missing verdict can block instead.",
        "Suppose a worker labels R1 as search. The check returns the expected labels to that worker. The other channel and shared digest can stay finished."],
      parent: [76, 514, "Hand off", "work",
        "Publish a completed child’s files to its parent. As soon as all siblings finish, dispatch the parent as another task. The same checks apply at every level.",
        "Python adds 18 and 12 users from reviews to 16 and 14 from support tickets. That makes 60 users affected by sync. Each user belongs to one group."],
      done: [220, 598, "Publish result", "end",
        "The root has its own acceptance criterion. Publish its saved file after acceptance. The history retains attempts, evidence and costs. A later revision can reuse unaffected work.",
        "Fix sync first. It affects half of all 120 users, ahead of search at 36 and exports at 24. The checked report took 14 worker calls offline."],
    },
    edges: [
      ["goal","plan","M220 55V90"],
      ["plan","solo","M155 112H100Q90 112 90 122V174","Direct",112,100],
      ["plan","team","M285 112H340Q350 112 350 122V174","Split",331,100],
      ["solo","ready","M90 217V270Q90 280 100 280H154"],
      ["team","ready","M350 217V270Q350 280 340 280H286"],
      ["ready","budget","M220 301V336"],
      ["budget","stop","M155 358H130","No",142,346],
      ["stop","ready","M76 337V323Q76 313 86 313H109Q119 313 119 303V290Q119 280 129 280H154","Continue",68,303],
      ["budget","work","M220 379V414","Yes",242,400],
      ["work","check","M220 457V492"],
      ["check","fix","M285 514H311","Fail",298,502],
      ["fix","budget","M364 493V368Q364 358 354 358H286","Retry",328,347],
      ["check","parent","M155 514H131","Child",143,500],
      ["parent","ready","M76 493V446Q76 436 66 436H18Q8 436 8 426V289Q8 280 17 280H89","Parent",39,424],
      ["check","done","M220 535V576","Root",248,558],
    ],
  };

  const documentFlow = {
    height: 790,
    nodes: {
      inputs: [220,34,"Collection","start",
        "Estimate how much text fits alongside the goal, checks and output. Plan all levels before dispatch. Every reading task uses the same scheduler and limits as ordinary work.",
        "What became of the girl the Tin Woodman thought was waiting for him? Start with Books 1 and 12 of L. Frank Baum’s Oz series. Expand an opening below to see the source text."],
      fits: [220,106,"Fits directly?","choice",
        "Small inputs can go straight to the task. For larger inputs Myrmia calculates the passage size and how many summaries can fit together.",
        "The two novels contain 447,691 bytes of chapter text. The example allows 2,000 bytes per passage and 400 bytes per summary, with a 4,096-token planning window."],
      direct: [362,106,"Use files","work",
        "Copy short files into the task workspace. Skip the reading tree and apply the task’s usual checks.",
        "A question about one short scene could take this path. To check the Tin Woodman’s assumption, we need to follow someone else’s story into a later book."],
      books: [220,178,"Books","work",
        "Make a branch for each nonempty file, preserving attachment order. A book summary depends on all its chapters. No worker has to read an entire long volume.",
        "The Wonderful Wizard of Oz introduces an unnamed girl. The Tin Woodman of Oz revisits her story. Each file gets a separate branch. Open the two book summaries to compare them."],
      chapters: [220,250,"Chapters","work",
        "Recognize numbered chapter headings. Plan each chapter separately. Unmarked prose goes straight to sectioning. A chapter that fits can use its single section summary.",
        "Each of these novels has 24 chapters. Their headings use Roman numerals in one edition and written numbers in the other. The example standardizes both before planning."],
      split: [220,322,"Sections","work",
        "Divide a long chapter at nearby text boundaries until each piece fits. Keep overlap within that chapter. Store the original file and byte range so the exact text stays accessible.",
        "The two novels yield 285 passages. Chapter 5 of the first book takes seven. Open the passages that produced clues below, or explore every section in the reading tree."],
      read: [220,394,"Read or merge","work",
        "At a leaf, read one passage. At a parent, combine an ordered group of summaries and remove duplicates. Save notes at every level. Ready siblings can work concurrently.",
        "The Python readers extract clues about the relationship. In Book 1, the Tin Woodman thinks the girl is still waiting. The reader keeps that detail but has no name for her."],
      valid: [220,466,"Notes fit?","choice",
        "Check both readers and mergers. Reject empty, heading-only or oversized notes. A length check cannot tell whether a crucial detail survived.",
        "A note can fit the 400-byte cap and still omit an important fact. The note about a husband keeps the speaker’s name but leaves out his."],
      again: [76,466,"Revise","warn",
        "Retry the failed node within the remaining allowance. An unresolved failure blocks the parent. The task harness handles stopping and continuing.",
        "If one chapter fails, the other book can retain its completed summary. Retry the affected branch before combining the collection."],
      more: [220,538,"Has parent?","choice",
        "When children finish, feed their notes to the next parent. Repeat inside each chapter, then each file, then the collection. An unpaired child advances unchanged.",
        "Seven sections in Chapter 5 become four notes, then two, then one. Pair the 24 chapter summaries in that book and repeat until there’s just one book summary."],
      merge: [362,538,"Group notes","work",
        "Group adjacent summaries within the current branch. Repeat the same read, check and group loop for summaries of summaries. The deepest branch determines the number of levels.",
        "The two novels take 284 merge calls across ten levels. With all 14 novels, the book summaries shrink from 14 to 7, 4, 2 and 1. The longest path then has 13 merges."],
      share: [220,610,"Share digest","work",
        "Pass the collection summary to dependent tasks. The owner also gets selected excerpts. A worker can use the reading tree to investigate another branch.",
        "The collection digest keeps just the shared subject, “Munchkin girl”. The worker needs a name and a marriage to answer the question. It can still search all the notes behind the digest."],
      enough: [220,682,"Evidence?","choice",
        "Decide whether the available evidence supports the answer. Search any completed level for context or reopen original passages for precise wording. Repeat as needed within the budget.",
        "The scripted reader uses the description to find the girl’s name. Search again with her name to locate the conversation about her husband. Then check what she actually says."],
      find: [76,682,"Summaries","work",
        "Search accepted notes across branches. Filter by section, chapter, file or collection, or navigate parent and child IDs. Unfinished summaries are unavailable.",
        "The first book’s Chapter 5 records the wait. Book 12, Chapter 18 identifies Nimmie Amee. Her name leads to Chapter 22, where she mentions her husband."],
      source: [364,682,"Originals","work",
        "Search original passages across the whole run, even if no summary mentions the fact. Keep the file and byte range. Page through longer matches by node and offset.",
        "“I married” also appears in the first book, where the Woodman is speaking hypothetically. In Book 12, Chapter 22, Nimmie herself says “I married Chopfyt”."],
      deliver: [220,754,"Check answer","end",
        "Check the assembled result in the task harness. When revising a summary, revisit tasks that used its saved version, including readers on other branches.",
        "The report names Nimmie Amee and Chopfyt. Its check covers both names and all three chapter references. Open the reading tree below to verify the sources yourself."],
    },
    edges: [
      ["inputs","fits","M220 55V84"],
      ["fits","direct","M285 106H308","Yes",297,93],
      ["fits","books","M220 127V156","No",240,146],
      ["books","chapters","M220 199V228","Each book",269,218],
      ["chapters","split","M220 271V300","Each chapter",276,290],
      ["split","read","M220 343V372","Each section",276,362],
      ["read","valid","M220 415V444"],
      ["valid","again","M155 466H130","No",142,454],
      ["again","read","M76 445V404Q76 394 86 394H154","Retry",110,382],
      ["valid","more","M220 487V516","Yes",241,506],
      ["more","merge","M285 538H308","Yes",297,526],
      ["merge","read","M362 517V404Q362 394 352 394H286","Repeat",362,454],
      ["more","share","M220 559V588","No",240,578],
      ["share","enough","M220 631V660"],
      ["enough","find","M155 682H130","Find",142,669],
      ["enough","source","M285 682H310","Read",298,669],
      ["find","enough","M76 661V641Q76 631 86 631H161Q171 631 171 641V660","Context",103,618],
      ["source","enough","M364 661V641Q364 631 354 631H279Q269 631 269 641V660","Quote",335,618],
      ["enough","deliver","M220 703V732","Yes",243,722],
      ["direct","deliver","M415 106H421Q430 106 430 116V744Q430 754 420 754H286","Direct",379,742],
    ],
  };

  const charts = { task, document: documentFlow };
  const tours = {
    task: ["goal", "plan", "team", "ready", "budget", "work", "check", "parent", "done"],
    document: ["inputs", "fits", "books", "chapters", "split", "read", "valid", "more",
               "merge", "share", "enough", "find", "source", "deliver"],
  };
  // Trace every transition between waypoints, including dependency and reading loops.
  function routeSteps(chart, tour) {
    const path = [];
    for (let i=1; i<tour.length; i++) {
      const end=tour[i];
      const paths=[[tour[i-1]]];
      const seen=new Set();
      while(paths.length) {
        const chain=paths.shift(), current=chain[chain.length-1];
        if(current===end) {
          path.push(chain);
          break;
        }
        if(seen.has(current))continue;
        seen.add(current);
        for(const [from,to] of chart.edges)if(from===current)paths.push([...chain,to]);
      }
    }
    return path;
  }
  const panels = new Map();
  const files = JSON.parse(document.querySelector("#walk-files")?.dataset.files || "{}");
  function evidence(folder, id, key) {
    folder.replaceChildren();
    const stage = {
      team: "goal", valid: "read", more: "merge", parent: "work", check: "work",
      enough: "share", budget: "ready",
    }[key] || key;
    for (const [type, name, contents] of files[id] || []) {
      if (type !== stage) continue;
      const file = element(folder, "details", "map-file");
      element(file, "summary", "", name);
      element(file, "pre", "", contents);
    }
  }
  let resetOther;
  const element = (parent, tag, cls, text) => {
    const node = document.createElement(tag);
    node.className = cls;
    if (text) node.textContent = text;
    parent.append(node);
    return node;
  };

  function draw(host) {
    const id = host.dataset.harness;
    const { height, nodes, edges } = charts[id];
    const tour = tours[id];
    const routes=routeSteps(charts[id],tour);
    const demo = id === "task" ? "Feedback triage" : "The Tin Woodman’s story";
    const canvas = element(host, "div", "map-canvas");
    // Only local diagram constants enter the SVG. The transparent strokes
    // give narrow arrows the same click behavior as their destination.
    const arrow = "arrow-" + id;
    canvas.innerHTML = `<svg viewBox="0 0 440 ${height}" aria-hidden="true">
      <defs><marker id="${arrow}" markerWidth="6" markerHeight="6" refX="5" refY="3" orient="auto">
        <path d="M0 0L6 3L0 6Z" fill="context-stroke"/></marker></defs>
      ${edges.map(([from,to,path,label,x,y]) => `<g data-from="${from}" data-to="${to}">
        <path d="${path}" class="route" marker-end="url(#${arrow})"/>
        <path d="${path}" class="hit"/>
        ${label ? `<text x="${x}" y="${y}">${label}</text>` : ""}
      </g>`).join("")}
      </svg>`;
    const controls = new Map();
    const panel = element(host, "div", "map-detail");
    const topline = element(panel, "div", "map-top");
    const counter = element(topline, "span", "map-label");
    const close = element(topline, "button", "map-close", "Close");
    const body = element(panel, "div", "map-copy");
    body.setAttribute("aria-live", "polite");
    const title = element(body, "strong", "map-title");
    const general = element(body, "p", "map-rule");
    const example = element(body, "div", "map-trace");
    element(example, "b", "map-label", demo);
    const note = element(example, "p", "map-example");
    const folder = element(example, "div", "map-files");
    const next = element(panel, "div", "map-routes");
    const actions = element(panel, "div", "map-actions");
    const back = element(actions, "button", "", "← Back");
    const forward = element(actions, "button", "", "Next →");
    let current;
    function select(key, walk = false, clicked = true) {
      if (clicked) {
        if (resetOther && resetOther !== reset) resetOther();
        resetOther = reset;
      }
      current = key;
      const [, , name, , rule, trace] = nodes[key];
      const index = tour.indexOf(key);
      const step = walk && index >= 0;
      for (const [k, button] of controls) button.setAttribute("aria-pressed", String(k === key));
      for (const line of canvas.querySelectorAll("g")) {
        const path=step && index>0 ? routes[index-1] : null;
        line.classList.toggle("selected",path ? path.some((k,i)=>k===line.dataset.from && path[i+1]===line.dataset.to) : line.dataset.from === key);
      }
      counter.textContent = step ? `Walkthrough · ${index + 1} / ${tour.length}` : "Explore the logic";
      title.textContent = name;
      general.textContent = rule;
      if (step && index>0 && routes[index-1]?.length>2){
        general.textContent += " Follow the highlighted route via " +
          routes[index-1].slice(1,-1).map(k=>nodes[k][2]).join(" → ")+".";
      }
      note.textContent = trace;
      evidence(folder, id, key);
      next.replaceChildren();
      if (!step) {
        element(next, "b", "map-label", "Follow a path");
        for (const [from, to] of edges) {
          if (from !== key) continue;
          const button = element(next, "button", "", nodes[to][2] + " →");
          button.onclick = () => {
            select(to);
            if (panel.classList.contains("floating")) close.focus({preventScroll:true});
            else controls.get(to).focus({preventScroll:true});
          };
        }
        const related = {team: "inputs", ready: "inputs", deliver: "ready"}[key];
        if (related) {
          const link = element(next, "button", "", related === "inputs" ? "Document harness ↗" : "Task harness ↗");
          link.onclick = () => {
            const target = panels.get(related);
            target.select(related);
            if (target.host.clientWidth >= 616) {
              target.host.scrollIntoView({block: "center"});
              target.button.focus({preventScroll:true});
            }
          };
        }
        if (next.children.length === 1) next.replaceChildren();
      }
      back.hidden = !step || index === 0;
      back.onclick = () => show(tour[index - 1], host);
      forward.textContent = step
        ? index === tour.length - 1 ? "Explore again" : "Next →"
        : "Start walkthrough →";
      forward.onclick = () => {
        if (step && index === tour.length - 1) select(key);
        else show(tour[step ? index + 1 : 0], host);
      };
      panel.classList.toggle("floating", clicked && host.clientWidth < 616);
      if (clicked && getComputedStyle(panel).position === "fixed") {
        panel.scrollTop = 0;
        close.focus({preventScroll:true});
        const rect = controls.get(key).getBoundingClientRect();
        const target = Math.max(96, panel.getBoundingClientRect().top / 2);
        window.scrollBy({top: rect.top + rect.height / 2 - target, behavior: "instant"});
      }
    }
    function reset() {
      select(current, false, false);
    }
    function dismiss() {
      panel.classList.remove("floating");
      controls.get(current).focus({preventScroll:true});
    }
    close.onclick = dismiss;
    panel.onkeydown = (e) => {
      if (e.key === "Escape" && panel.classList.contains("floating")) dismiss();
    };
    for (const [key, [x, y, name, kind]] of Object.entries(nodes)) {
      const button = element(canvas, "button", "map-node " + kind, name);
      button.dataset.key = key;
      button.style.left = (x / 440 * 100) + "%";
      button.style.top = (y / height * 100) + "%";
      if (x !== 220) button.classList.add("small");
      button.onclick = () => select(key);
      controls.set(key, button);
      panels.set(key, { host, select, forward, button });
    }
    for (const line of canvas.querySelectorAll("g")) {
      line.onclick = () => select(line.dataset.to);
    }
    select(Object.keys(nodes)[0], false, false);
  }

  function show(key, prior) {
    const { host, select, forward } = panels.get(key);
    select(key, true);
    if (host.clientWidth >= 616 && host !== prior) host.scrollIntoView({block: "center"});
    forward.focus({preventScroll:true});
  }

  function readingTree(host, nodes) {
    const branches = new Set(Object.values(nodes).flatMap(node => node.children));
    const root = Object.keys(nodes).find(key => !branches.has(key));
    const jumps = element(host, "div", "tree-jumps");
    const clues = {};
    function branch(parent, key) {
      const node = nodes[key];
      const group = element(parent, "details", "tree-node");
      const heading = element(group, "summary", "", key === root ? "Collection" : node.title);
      group.open = key === root;
      element(group, "p", "", node.text);
      if (node.clue) clues[node.clue] = heading;
      if (node.passage) {
        const source = element(group, "details", "tree-source");
        element(source, "summary", "", "Original passage");
        const passage = element(source, "pre", "");
        if (node.highlight) {
          const [before, after] = node.passage.split(node.highlight);
          passage.append(before);
          clues[node.clue] = element(passage, "mark", "", node.highlight);
          clues[node.clue].tabIndex = -1;
          passage.append(after);
        } else passage.textContent = node.passage;
      }
      for (const child of node.children) branch(group, child);
    }
    branch(host, root);
    for (const [clue, name] of [
      ["first", "1 · The wait"], ["identity", "2 · Her name"],
      ["scene", "3 · The reunion"], ["source", "4 · Her answer"],
    ]) {
      const button = element(jumps, "button", "", name);
      button.onclick = () => {
        const target = clues[clue];
        for (let group = target.parentElement; group !== host; group = group.parentElement) {
          if (group.tagName === "DETAILS") group.open = true;
        }
        target.focus({preventScroll:true});
        // Center the excerpt inside its own scroller before positioning the page.
        if (target.tagName === "MARK") {
          const pre = target.parentElement;
          pre.scrollTop += target.getBoundingClientRect().top -
            pre.getBoundingClientRect().top - pre.clientHeight / 2;
          pre.scrollIntoView({block:"center", behavior:"instant"});
        } else target.scrollIntoView({block:"center", behavior:"instant"});
      };
    }
  }

  const treeHost = document.querySelector("#reading-tree");
  if (treeHost && files.tree) readingTree(treeHost, files.tree);
  document.querySelectorAll("[data-harness]").forEach(draw);
  document.querySelectorAll("[data-walk]").forEach((button) => {
    button.hidden = false;
    button.onclick = () => show(button.dataset.walk);
  });
})();
