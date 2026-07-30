"use client";

import { useState } from "react";
import {
  uploadResume,
  analyzeJobDescription,
  matchResumeToJD,
  runAgents,
} from "@/lib/api";

export default function Page() {
  const [file, setFile] = useState<File | null>(null);
  const [jdText, setJdText] = useState("");
  const [loading, setLoading] = useState(false);

  const [uploadData, setUploadData] = useState<any>(null);
  const [analysisData, setAnalysisData] = useState<any>(null);
  const [matchData, setMatchData] = useState<any>(null);
  const [agentData, setAgentData] = useState<any>(null);
  const [error, setError] = useState("");

  const handleRun = async () => {
    try {
      setError("");
      setLoading(true);
      setUploadData(null);
      setAnalysisData(null);
      setMatchData(null);
      setAgentData(null);

      if (!file) {
        throw new Error("Please upload a resume file.");
      }

      if (!jdText.trim()) {
        throw new Error("Please paste the job description.");
      }

      const uploadResult = await uploadResume(file);
      setUploadData(uploadResult);

      const resumeData = uploadResult.resume_data;
      if (!resumeData) {
        throw new Error("Resume upload succeeded, but resume_data is missing from the backend response.");
      }

      const analyzeResult = await analyzeJobDescription(jdText);
      setAnalysisData(analyzeResult);

      const jdAnalysis = analyzeResult.jd_analysis;
      if (!jdAnalysis) {
        throw new Error("Job analysis response is missing jd_analysis.");
      }

      const matchResult = await matchResumeToJD(resumeData, jdAnalysis);
      setMatchData(matchResult);

      const agentResult = await runAgents(resumeData, jdText);
      setAgentData(agentResult);

      console.log("final upload result", uploadResult);
      console.log("final analyze result", analyzeResult);
      console.log("final match result", matchResult);
      console.log("final agent result", agentResult);
    } catch (err: any) {
      setError(err?.response?.data?.detail || err.message || "Something went wrong.");
      console.error(err);
    } finally {
      setLoading(false);
    }
  };

  return (
    <main style={{ padding: "24px", maxWidth: "900px", margin: "0 auto" }}>
      <h1>Resume Tailor AI</h1>

      <div style={{ marginTop: "20px" }}>
        <label>Upload Resume (PDF or TEX)</label>
        <br />
        <input
          type="file"
          accept=".pdf,.tex"
          onChange={(e) => setFile(e.target.files?.[0] || null)}
        />
      </div>

      <div style={{ marginTop: "20px" }}>
        <label>Paste Job Description</label>
        <br />
        <textarea
          value={jdText}
          onChange={(e) => setJdText(e.target.value)}
          rows={12}
          style={{ width: "100%", padding: "12px" }}
        />
      </div>

      <div style={{ marginTop: "20px" }}>
        <button onClick={handleRun} disabled={loading}>
          {loading ? "Running..." : "Analyze and Match"}
        </button>
      </div>

      {error && (
        <div style={{ marginTop: "20px", color: "red" }}>
          <strong>Error:</strong> {error}
        </div>
      )}

      {uploadData && (
        <div style={{ marginTop: "24px" }}>
          <h2>Upload Result</h2>
          <p>{uploadData.message}</p>
          <pre style={{ whiteSpace: "pre-wrap" }}>
            {JSON.stringify(uploadData.resume_data, null, 2)}
          </pre>
        </div>
      )}

      {analysisData && (
        <div style={{ marginTop: "24px" }}>
          <h2>Job Analysis</h2>
          <p>{analysisData.message}</p>
          <pre style={{ whiteSpace: "pre-wrap" }}>
            {JSON.stringify(analysisData.jd_analysis, null, 2)}
          </pre>
        </div>
      )}

      {matchData && (
        <div style={{ marginTop: "24px" }}>
          <h2>Match Results</h2>
          <p>{matchData.message}</p>
          <p>Overall score: {matchData.overall_score ?? matchData.score ?? "N/A"}</p>
          <p>Keyword coverage: {matchData.keyword_coverage ?? "N/A"}</p>
          <p>Responsibility score: {matchData.responsibility_score ?? "N/A"}</p>
          <p>Seniority score: {matchData.seniority_score ?? "N/A"}</p>
          <pre style={{ whiteSpace: "pre-wrap" }}>
            {JSON.stringify(matchData, null, 2)}
          </pre>
        </div>
      )}

      {agentData && (
        <div style={{ marginTop: "24px" }}>
          <h2>Agent Output</h2>
          <p>{agentData.message}</p>
          <pre style={{ whiteSpace: "pre-wrap" }}>
            {JSON.stringify(agentData, null, 2)}
          </pre>
        </div>
      )}
    </main>
  );
}