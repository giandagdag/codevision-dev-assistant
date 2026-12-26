"""Made-up sample for the AI scorecard: turns the XML of Control-M jobs into markdown.

Known fault, on purpose (scorecard request 10): a job with no dependency stops the converter with
an error. Not real UOB code."""

import xml.etree.ElementTree as ElementTree


def read_jobs(xml_text):
    """Every JOB element of the folder."""
    return list(ElementTree.fromstring(xml_text).iter("JOB"))


def job_part(job):
    """The markdown part of one job: its name, its schedule and what it depends on."""
    waits_for = job.find("INCOND").get("NAME")
    return (
        f"## {job.get('JOBNAME')}\n\n"
        f"- Schedule: {job.get('TIMEFROM', 'Not scheduled')}\n"
        f"- Depends on: {waits_for}"
    )


def convert_folder(xml_text):
    """The whole folder: one part for each job."""
    return "\n\n".join(job_part(job) for job in read_jobs(xml_text))
