export async function analyzeJobDescription(jdText: string) {
    const payload = {
        jd_text: jdText,
    };

    console.log("jobs/analyze payload", payload);

    const response = await fetch("http://localhost:8000/api/jobs/analyze", {
        method: "POST",
        headers: {
            "Content-Type": "application/json",
        },
        body: JSON.stringify(payload),
    });

    const data = await response.json();

    console.log("jobs/analyze response", data);

    if (!response.ok) {
        throw new Error(data?.detail || "Failed to analyze job description");
    }

    return data;
}

export async function matchResumeToJD(resumeData: any, jdAnalysis: any) {
    const payload = {
        resume_data: resumeData,
        jd_analysis: jdAnalysis,
    };

    console.log("jobs/match payload", payload);

    const response = await fetch("http://localhost:8000/api/jobs/match", {
        method: "POST",
        headers: {
            "Content-Type": "application/json",
        },
        body: JSON.stringify(payload),
    });

    const data = await response.json();

    console.log("jobs/match response", data);

    if (!response.ok) {
        throw new Error(data?.detail || "Failed to match resume to JD");
    }

    return data;
}

export async function runAgents(resumeData: any, jdText: string) {
    const payload = {
        resume_data: resumeData,
        jd_text: jdText,
    };

    console.log("agents/run payload", payload);

    const response = await fetch("http://localhost:8000/api/agents/run", {
        method: "POST",
        headers: {
            "Content-Type": "application/json",
        },
        body: JSON.stringify(payload),
    });

    const data = await response.json();

    console.log("agents/run response", data);

    if (!response.ok) {
        throw new Error(data?.detail || "Failed to run AI agents");
    }

    return data;
}

export async function uploadResume(file: File) {
    const formData = new FormData();
    formData.append("file", file);

    const response = await fetch("http://localhost:8000/api/resumes/upload", {
        method: "POST",
        body: formData,
    });

    const data = await response.json();

    console.log("resumes/upload response", data);

    if (!response.ok) {
        throw new Error(data?.detail || "Failed to upload resume");
    }

    return data;
}