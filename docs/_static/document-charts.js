(() => {
  const { el, fmt, tableChart } = window.MyrmiaCharts;
  const llama = ["solo", ["small"]];
  const qwen = ["large-model", ["large"]];
  const llamaPlan = ["split", ["myrmia", "small"]];
  const qwenPlan = ["team", ["myrmia", "large"]];
  const f1 = { total: 100, format: (n) => n.toFixed(2) + " / 100" };

  if (el("oz-metric")) {
    tableChart("oz", {
      table: "oz-results",
      name: ([worker, method]) => worker.split(" ")[0] + " · " + method,
      styles: [llama, llamaPlan, llamaPlan, llamaPlan, qwen, qwenPlan, qwenPlan, qwenPlan],
      metrics: [
        {
          column: 5,
          total: 16,
          label: "Grounded answers",
          note: "This requires the right answer, chapter and passage. Without access to the books, even a lucky guess scores zero.",
        },
        {
          column: 3,
          total: 16,
          label: "Exact answers",
          note: "Qwen answered every question correctly when Python found the passage and Qwen wrote the citation.",
        },
        {
          column: 2,
          total: 16,
          label: "Passages found",
          note: "Python found all the required passages for both models. This alone says nothing about the final answer.",
        },
        {
          column: 4,
          total: 16,
          label: "Correct citations",
          note: "Python attached every citation correctly. The model could still give the wrong answer.",
        },
        {
          column: 6,
          label: "Two-book answers",
          note: "This counts fully grounded answers to the two questions that needed two books. One answer changes the score by 50 points.",
        },
        {
          column: 7,
          lower: true,
          label: "Model calls",
          note: "Only Qwen requested passages itself. It took 18 follow-up calls. The shared Python indexing work is excluded.",
        },
      ],
    });
  }

  if (el("count-metric")) {
    tableChart("count", {
      table: "count-results",
      styles: [llamaPlan, llamaPlan],
      metrics: [
        {
          column: 2,
          label: "Exact answers",
          note: "The same 256 questions went to both settings. A missing answer counts as incorrect.",
        },
        {
          column: 1,
          label: "All facts visible",
          note: "The fourth article supplied the last missing evidence for 14 questions. The model still had to use it correctly.",
        },
        {
          column: 3,
          label: "Answer and evidence",
          note: "The model had to give the exact answer and cite every required sentence with no extra citations.",
        },
        {
          column: 4,
          label: "Joint F1",
          ...f1,
          note: "This score gives partial credit for answering and citing the right sentences together.",
        },
        {
          column: 6,
          label: "Reported tokens",
          lower: true,
          note: "Each setting made 256 calls. The totals include prompt and response tokens on calls that reported usage.",
        },
      ],
    });
  }

  if (el("passage-metric")) {
    tableChart("passage", {
      table: "passage-results",
      styles: [llama, llamaPlan, llamaPlan, llama, llamaPlan, llamaPlan],
      metrics: [
        {
          column: 3,
          label: "Answer and evidence",
          note: "With the same evidence-first prompt, three selected articles gave six complete matches. All ten gave three.",
        },
        {
          column: 1,
          label: "Exact answers",
          note: "When asked for evidence first, Llama answered one more question correctly with all ten articles.",
        },
        {
          column: 2,
          label: "Exact evidence",
          note: "This counts a correct set of supporting sentences even if the answer was wrong.",
        },
        {
          column: 6,
          label: "Joint F1",
          ...f1,
          note: "Partial credit reflects both answer words and supporting sentences. A missing answer scores zero.",
        },
        {
          table: "passage-effort",
          column: 5,
          label: "All facts visible",
          note: "Search kept all the needed sentences on 49 questions. The two Llama readers kept them on six.",
        },
        {
          table: "passage-effort",
          column: 6,
          lower: true,
          label: "Unseen references",
          note: "These responses cite at least one sentence the writer never saw.",
        },
        {
          table: "passage-effort",
          column: 1,
          lower: true,
          label: "Model calls",
          note: "Python search uses no model calls. Revision adds one call per question.",
        },
        {
          table: "passage-effort",
          column: 3,
          lower: true,
          label: "Reported tokens",
          note: "These totals omit calls that reached the output limit. See the usage column for coverage.",
        },
        {
          table: "passage-effort",
          column: 4,
          lower: true,
          label: "Elapsed time",
          format: (n) => fmt(n) + " s",
          note: "Elapsed seconds include Python work and failed calls. Each strategy ran separately.",
        },
      ],
    });
  }

  if (!el("hotpot-metric")) return;

  tableChart("hotpot", {
    table: "hotpot-results",
    styles: [llama, llamaPlan, qwen, qwenPlan],
    metrics: [
      {
        column: 1,
        label: "Exact answers",
        note: "With readers, Llama got one more answer right and Qwen got 14 fewer. Switch to “Answer and evidence” to check their sources.",
      },
      {
        column: 3,
        label: "Answer and evidence",
        note: "Qwen lost 12 exact matches when readers chose the evidence. Every required sentence had to be cited, with no extras.",
      },
      {
        column: 2,
        label: "Exact evidence",
        note: "This counts correct sets of references even when the answer was wrong.",
      },
      {
        column: 6,
        label: "Joint F1",
        ...f1,
        note: "Even with partial credit for answers and citations, Qwen did best with all ten articles.",
      },
      {
        column: 4,
        label: "Answer F1",
        ...f1,
        note: "This gives partial credit for words shared with the expected answer.",
      },
      {
        column: 5,
        label: "Evidence F1",
        ...f1,
        note: "This gives partial credit for citing some of the right sentences.",
      },
      {
        table: "hotpot-effort",
        column: 1,
        lower: true,
        label: "Model calls",
        note: "Each reader plan made two calls to select sentences and one to answer.",
      },
      {
        table: "hotpot-effort",
        column: 2,
        lower: true,
        label: "Calls at the output limit",
        note: "The limit was 128 output tokens per call. Qwen lost 19 reader responses and one final answer.",
      },
      {
        table: "hotpot-effort",
        column: 4,
        lower: true,
        label: "Reported tokens",
        note: "Reader totals undercount usage. Calls that hit the output limit contributed no token counts.",
      },
      {
        table: "hotpot-effort",
        column: 5,
        lower: true,
        label: "Elapsed time",
        format: (n) => fmt(n) + " s",
        note: "Both models took longer with readers. Compare each model with itself because the servers differed.",
      },
    ],
  });

  tableChart("visibility", {
    table: "hotpot-visibility",
    styles: [llamaPlan, qwenPlan],
    metrics: [
      {
        column: 2,
        label: "Questions with all facts",
        note: "The direct prompts included every fact for all 64 questions. Both reader plans kept every fact for fewer than half of the questions.",
      },
      {
        column: 1,
        label: "Supporting facts kept",
        note: "Across all 64 questions the answer key lists 160 supporting sentences. Each sentence counts once per question.",
      },
      {
        column: 3,
        lower: true,
        label: "No evidence sent",
        note: "Neither reader supplied a usable sentence. The final worker still received the question.",
      },
      {
        column: 4,
        lower: true,
        label: "Unseen text cited",
        note: "This counts answers with at least one reference missing from the writer’s prompt.",
      },
      {
        column: 5,
        label: "Verified joint F1",
        ...f1,
        note: "Disallowing credit for unseen sentences brings Llama down from 12.20 to 11.57. Qwen’s score stays the same.",
      },
    ],
  });

  tableChart("replay", {
    table: "hotpot-replay",
    styles: [llama, ["split", ["small", "large"]], qwen],
    metrics: [
      {
        column: 1,
        total: 64,
        label: "Exact answers",
        note: "The rule would have skipped 11 Qwen calls and scored three fewer exact answers overall.",
      },
      {
        column: 2,
        total: 64,
        label: "Answer and evidence",
        note: "Only one of the 11 Llama answers kept by the rule had both the answer and evidence exactly right.",
      },
      {
        column: 3,
        lower: true,
        label: "Model calls",
        note: "The rule starts with 64 Llama calls, then asks Qwen 53 of the same questions.",
      },
      {
        column: 4,
        lower: true,
        label: "Qwen tokens",
        note: "The rule would save 15.8% of Qwen’s tokens. Switch to total tokens to include the Llama calls.",
      },
      {
        column: 5,
        lower: true,
        label: "Total tokens",
        note: "Counting both models, the rule would use 79% more tokens than Qwen alone.",
      },
    ],
  });
})();
