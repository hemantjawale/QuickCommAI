import { jsx as _jsx, jsxs as _jsxs } from "react/jsx-runtime";
import { useRef, useState } from 'react';
import { createRoot } from 'react-dom/client';
import { ArrowUpRight, Cpu, FileCheck2, Orbit, Play, Download, } from 'lucide-react';
import '@fontsource-variable/inter';
import '@fontsource-variable/manrope';
import data from '../../app/reports.json';
import { baseURL, loadQwen, decide } from '../src/browserModel';
import './style.css';
function Studio() {
    const model = useRef(null);
    const [company, select] = useState(0);
    const [topic, choose] = useState(0);
    const [busy, setBusy] = useState(false);
    const [status, update] = useState('Model off');
    const [result, show] = useState('');
    const [error, fail] = useState('');
    const report = data[company];
    const section = report.sections[topic];
    const row = {
        ...section,
        company: report.company,
        period_end: report.period_end,
        url: report.url,
    };
    async function run(file) {
        if (busy)
            return;
        setBusy(true);
        fail('');
        show('');
        try {
            model.current ??= await loadQwen(update, file);
            update('Reading the passage…');
            const start = performance.now();
            const decision = await decide(model.current, row);
            show(decision);
            update('Ready · ' +
                ((performance.now() - start) / 1000).toFixed(1) +
                ' s inference');
        }
        catch (err) {
            fail((err instanceof Error ? err.message : 'Model failed').slice(0, 170));
            update('Model unavailable');
            await model.current?.exit().catch(() => undefined);
            model.current = null;
        }
        finally {
            setBusy(false);
        }
    }
    return (_jsxs("main", { children: [_jsxs("header", { children: [_jsxs("b", { children: [_jsx(Orbit, {}), " QuickCommAI"] }), _jsxs("a", { href: "https://quickcomm-ai.onrender.com/", children: ["Network ", _jsx(ArrowUpRight, {})] })] }), _jsx("p", { className: "kicker", children: "REPORT LAB \u00A0 / \u00A0 PHASE 19 ADAPTER" }), _jsx("h1", { children: "Would the agent reply?" }), _jsx("p", { children: "Choose a published metric. Run our fine-tuned Qwen model to see how it handles the evidence on your device." }), _jsxs("div", { className: "grid", children: [_jsxs("section", { children: [_jsxs("label", { children: ["Company", _jsx("select", { disabled: busy, value: company, onChange: (e) => {
                                            select(+e.target.value);
                                            choose(0);
                                            show('');
                                        }, children: data.map((r, i) => (_jsx("option", { value: i, children: r.company }, r.company))) })] }), _jsxs("label", { children: ["Report topic", _jsx("select", { disabled: busy, value: topic, onChange: (e) => {
                                            choose(+e.target.value);
                                            show('');
                                        }, children: report.sections.map((s, i) => (_jsx("option", { value: i, children: s.topic }, s.topic))) })] }), _jsxs("div", { className: "source", children: [_jsxs("b", { children: [_jsx(FileCheck2, {}), " Reviewed summary"] }), _jsx("p", { children: row.text }), _jsxs("small", { children: ["Period ended ", row.period_end] }), _jsxs("a", { href: row.url + '#page=' + row.page, target: "_blank", rel: "noreferrer", children: [report.title, " \u00B7 p. ", row.page, " ", _jsx(ArrowUpRight, {})] })] })] }), _jsxs("section", { children: [_jsxs("b", { children: [_jsx(Cpu, {}), " Qwen2.5 \u00B7 1.5B"] }), _jsxs("div", { className: "chips", children: [_jsx("span", { children: "4-bit" }), _jsx("span", { children: "LoRA" }), _jsx("span", { children: "Browser CPU" })] }), _jsx("p", { role: "status", children: status }), !model.current && (_jsx("small", { children: "First run downloads about 1.15 GB. Use a desktop browser with several GB of free memory. Files are cached when possible." })), _jsxs("button", { disabled: busy, onClick: () => run(), children: [model.current ? _jsx(Play, {}) : _jsx(Download, {}), busy
                                        ? 'Working…'
                                        : model.current
                                            ? 'Run decision'
                                            : 'Load model and run'] }), error && (_jsxs("p", { role: "alert", children: [error, ". Try a recent desktop browser or select the verified base file below."] })), !busy && !model.current && (_jsxs("details", { children: [_jsx("summary", { children: "Already have the base file?" }), _jsxs("small", { children: ["Choose baseline-1.5b.gguf or the", ' ', _jsx("a", { href: baseURL, children: "original Q4_K_M file" }), ". The 37 MB adapter loads separately."] }), _jsx("input", { "aria-label": "Qwen base file", type: "file", accept: ".gguf", onChange: (e) => {
                                            const f = e.target.files?.[0];
                                            if (f)
                                                void run(f);
                                        } })] })), result && (_jsxs("div", { className: "result", children: [_jsx("strong", { children: result }), _jsx("p", { children: result === 'REPLY'
                                            ? 'The agent would reply using the reviewed summary.'
                                            : result === 'IGNORE'
                                                ? 'The agent would stay silent.'
                                                : 'The agent would ask for more information.' })] }))] })] }), _jsxs("footer", { children: ["Public report snapshot \u00B7 No posts are published.", ' ', _jsxs("a", { href: "https://github.com/hemantjawale/QuickCommAI", children: ["View project ", _jsx(ArrowUpRight, {})] })] })] }));
}
createRoot(document.getElementById('root')).render(_jsx(Studio, {}));
